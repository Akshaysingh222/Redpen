"""RedPen review engine.

Pipeline: mask contact details -> detect project type -> check the decision
checklist -> find features, vague words and contradictions -> (optional) add
AI proposals that pass the quote check -> build highlight segments and score.
"""

from __future__ import annotations

import re
from typing import Callable

from . import llm, rules
from .privacy import mask
from .textmatch import find_span

MAX_CHARS = 6000
SOFTENER = re.compile(r"\b(?:if possible|ideally|hopefully|maybe|around|roughly|approx(?:imately)?|or so)\b", re.I)
CLAUSE_END = re.compile(r"[.!?;\n]")
LIST_INTRO = re.compile(r"\bpages?\s+(?:like|such as|including|:)\s*([^.!?\n]+)", re.I)


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------

def _quote(text: str, start: int, end: int, source: str = "request") -> dict:
    while start < end and text[start] in " \t\n,;": start += 1       # never quote leading/trailing spaces or commas
    while end > start and text[end - 1] in " \t\n,;": end -= 1
    return {"text": text[start:end], "start": start, "end": end, "source": source}


def _overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def _dedupe_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Drop spans contained in or overlapping a longer one."""
    out: list[tuple[int, int]] = []
    for s in sorted(spans, key=lambda s: (s[0] - s[1], s[0])):  # longest first
        if not any(_overlaps(s, o) for o in out):
            out.append(s)
    return sorted(out)


def _matches(patterns: list[re.Pattern], text: str) -> list[tuple[int, int]]:
    spans = [(m.start(), m.end()) for p in patterns for m in p.finditer(text) if m.end() > m.start()]
    return _dedupe_spans(spans)


def _clause(text: str, pos: int) -> tuple[int, int]:
    """Start and end of the clause around ``pos``."""
    start = max((m.end() for m in CLAUSE_END.finditer(text, 0, pos)), default=0)
    m = CLAUSE_END.search(text, pos)
    return start, (m.start() if m else len(text))


def _softened(text: str, span: tuple[int, int]) -> tuple[int, int] | None:
    """If a softener ('if possible', 'around'...) sits in the same clause,
    return the span widened to include it."""
    c0, c1 = _clause(text, span[0])
    m = SOFTENER.search(text, c0, c1)
    if not m:
        return None
    return min(span[0], m.start()), max(span[1], m.end())


# --------------------------------------------------------------------------
# detection steps
# --------------------------------------------------------------------------

def _nice(label: str) -> str:
    """'admin_panel' -> 'Admin panel'; leaves normal labels alone."""
    if "_" in label or label == label.lower():
        label = label.replace("_", " ").strip()
        return label[:1].upper() + label[1:]
    return label


def detect_type(text: str) -> tuple[str, tuple[int, int] | None]:
    order = ["design", "video", "content", "app", "website", "approval"]  # ties go to new-project types
    best, best_score, best_span = "general", 0, None
    for key in order:
        found = list(rules.PROJECT_TYPES[key]["pattern"].finditer(text))
        if len(found) > best_score:
            best, best_score, best_span = key, len(found), (found[0].start(), found[0].end())
    return best, best_span


def _type_quote(text: str, span: tuple[int, int]) -> tuple[int, int]:
    """Extend 'website' to 'website for our bakery' where the client said so."""
    stop = r"(?:with|and|that|which|to|but|this|next|by|before|in|on|so|it)\b"
    tail = re.compile(
        rf"\s+for\s+(?:my|our|a|an|the)\s+(?:(?!{stop})[\w'&-]+\b\s*){{1,4}}",
        re.I,
    ).match(text, span[1])
    if tail:
        end = tail.end()
        while end > span[1] and text[end - 1].isspace():
            end -= 1
        return span[0], end
    return span


def check_field(key: str, text: str, source: str = "request") -> dict:
    spec = rules.FIELDS[key]
    confirmed = _matches(spec.confirm, text)
    unclear = _matches(spec.unclear, text)
    if key == "deadline":
        # "we can discuss it tomorrow" is a meeting, not a delivery date
        talk = re.compile(r"\b(?:discuss|meeting|meet|call|talk|reschedul)", re.I)
        confirmed = [c for c in confirmed if not talk.search(text, *_clause(text, c[0]))]
    if key in ("deadline", "budget"):
        firm = []
        for s in confirmed:
            soft = _softened(text, s)
            if soft:
                unclear.append(soft)
            else:
                firm.append(s)
        confirmed = firm
        unclear = _dedupe_spans(unclear)
    # "4-5 pages": a range wins over the single number inside it
    confirmed = [c for c in confirmed if not any(u[0] <= c[0] and c[1] <= u[1] for u in unclear)]
    # a span counted as confirmed shouldn't also count as unclear
    unclear = [u for u in unclear if not any(_overlaps(u, c) for c in confirmed)]
    if confirmed:
        status, spans, note = "confirmed", confirmed, ""
    elif unclear:
        status, spans, note = "unclear", unclear, spec.unclear_note
    else:
        status, spans, note = "missing", [], ""
    return {
        "id": f"field-{key}",
        "kind": "field",
        "field": key,
        "status": status,
        "label": spec.label,
        "quotes": [_quote(text, a, b, source) for a, b in spans],
        "note": note,
        "question": None if status == "confirmed" else spec.question,
        "options": [],
        "priority": spec.priority,
        "source": "rules" if source == "request" else source,
    }


def find_features(text: str, source: str = "request") -> list[dict]:
    items: dict[str, dict] = {}
    taken: list[tuple[int, int]] = []
    for pattern, label in rules.FEATURES:
        for m in pattern.finditer(text):
            span = (m.start(), m.end())
            if any(_overlaps(span, t) for t in taken):
                continue
            taken.append(span)
            item = items.setdefault(label, {
                "id": f"feature-{re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-')}",
                "kind": "feature", "field": "features", "status": "confirmed",
                "label": label, "quotes": [], "note": "", "question": None,
                "options": [], "priority": 9, "source": "rules" if source == "request" else source,
            })
            item["quotes"].append(_quote(text, *span, source))
    # named pages: "pages like home, about, listings, contact"
    for m in LIST_INTRO.finditer(text):
        base = m.start(1)
        for part in re.finditer(r"[A-Za-z][A-Za-z '&-]{1,25}", m.group(1)):
            name = part.group(0).strip()
            name = re.sub(r"^(?:and|&)\s+", "", name, flags=re.I).strip()
            if not name or len(name.split()) > 3:
                continue
            s = base + m.group(1).find(name, part.start())
            span = (s, s + len(name))
            label = f"{name[:1].upper()}{name[1:]} page"
            if any(_overlaps(span, t) for t in taken):
                continue
            taken.append(span)
            items.setdefault(label, {
                "id": f"page-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}",
                "kind": "feature", "field": "features", "status": "confirmed",
                "label": label, "quotes": [_quote(text, *span, source)], "note": "",
                "question": None, "options": [], "priority": 9,
                "source": "rules" if source == "request" else source,
            })
    return list(items.values())


def find_vague(text: str, taken: list[tuple[int, int]]) -> list[dict]:
    out = []
    for i, v in enumerate(rules.VAGUE):
        spans = [(m.start(), m.end()) for m in v.pattern.finditer(text)]
        spans = [s for s in spans if not any(_overlaps(s, t) for t in taken)]
        if not spans:
            continue
        out.append({
            "id": f"vague-{i}", "kind": "vague", "field": None, "status": "unclear",
            "label": v.label, "quotes": [_quote(text, *s) for s in spans],
            "note": "", "question": v.question, "options": v.options,
            "priority": v.priority, "source": "rules",
        })
    return out


def find_conflicts(text: str) -> list[dict]:
    out = []
    for i, c in enumerate(rules.CONFLICTS):
        a = c.a.search(text)
        b = c.b.search(text)
        if not a or not b or _overlaps((a.start(), a.end()), (b.start(), b.end())):
            continue
        out.append({
            "id": f"conflict-{i}", "kind": "conflict", "field": None, "status": "unclear",
            "label": c.label,
            "quotes": [_quote(text, a.start(), a.end()), _quote(text, b.start(), b.end())],
            "note": "These two parts of the request pull in different directions.",
            "question": c.question, "options": [], "priority": 0, "source": "rules",
        })
    return out


# --- the client changed their mind: two different values for the same decision ---------
_MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec"
_AMOUNT = re.compile(
    r"(?i)(?:\b(?:budget|pay|paying|price|cost|charge|fee|rate)\b[^.\n?!]{0,25}?|)"
    r"(?:₹|rs\.?\s?|inr\s?)\s?(\d[\d,]*(?:\.\d+)?)\s?(k|lakh|lac)?\b"
    r"|\b(?:budget|pay|paying)\b(?:\s+(?:is|of|now|only|max|maximum|around|about|:))*\s*(\d[\d,]*)\s?(k|lakh|lac)\b")
_DATE = re.compile(rf"(?i)\b(?:by|before|on|deadline(?:\s+is)?|due|till|until)\s+(?:the\s+)?(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTHS})[a-z]*\b")
_PAGES = re.compile(r"(?i)\b(\d{1,2})\s+pages?\b")
_EACH = re.compile(r"(?i)^\s*(?:per|each|a|an|for each|every|advance|upfront|deposit|token|extra|more|off|discount|now as advance|as advance)\b")


def _amount(num: str, unit: str | None) -> int:
    v = float(num.replace(",", ""))
    return int(v * {"k": 1_000, "lakh": 100_000, "lac": 100_000}.get((unit or "").lower(), 1))


def find_changes(text: str) -> list[dict]:
    """Flag a decision stated twice with different values, e.g. 'Budget ₹15,000' then 'budget ₹12,000'.
    Per-unit prices ('₹800 per post') are ignored: they are rates, not a second budget."""
    found = {"budget": [], "deadline": [], "pages": []}
    for m in _AMOUNT.finditer(text):
        num, unit = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        if _EACH.match(text[m.end():m.end() + 12]):
            continue
        found["budget"].append((m.start(), m.end(), _amount(num, unit)))
    for m in _DATE.finditer(text):
        found["deadline"].append((m.start(), m.end(), (int(m.group(1)), m.group(2).lower()[:3])))
    for m in _PAGES.finditer(text):
        found["pages"].append((m.start(), m.end(), int(m.group(1))))
    out = []
    labels = {"budget": "The budget changed", "deadline": "The deadline changed", "pages": "The number of pages changed"}
    for key, hits in found.items():
        distinct = []
        for h in hits:
            if all(h[2] != d[2] for d in distinct):
                distinct.append(h)
        if len(distinct) < 2:
            continue
        first, last = distinct[0], distinct[-1]
        out.append({
            "id": f"change-{key}", "kind": "conflict", "field": key, "status": "unclear",
            "label": labels[key], "quotes": [_quote(text, first[0], first[1]), _quote(text, last[0], last[1])],
            "note": "The message gives two different values. Confirm which one is final before quoting.",
            "question": f"You mentioned {text[first[0]:first[1]].strip()} and later {text[last[0]:last[1]].strip()}. Which one is final?",
            "options": [], "priority": 0, "source": "rules",
        })
    return out


FIELD_HINTS = [
    ("deadline", r"deadline|due|date|by when|deliver"), ("budget", r"budget|price|cost|pay|fee|rate|charge"),
    ("pages", r"\bpages?\b"), ("platform", r"platform|android|ios|iphone|mobile"), ("audience", r"audience|target|reader"),
    ("tone", r"\btone\b|voice|style of writing"), ("length", r"word|length|number of (?:posts|articles)|how many posts"),
    ("format_size", r"format|size|dimension"), ("video_count", r"number of videos|how many videos|episodes|video count"),
    ("video_length", r"duration|video length|seconds|minutes"), ("content_owner", r"content|photos|text provided|who provides|assets"),
    ("revisions", r"revision|rounds of changes"), ("domain_hosting", r"domain|hosting"), ("admin_panel", r"admin"),
    ("seo", r"\bseo\b|keyword"), ("options_count", r"options|concepts"), ("brand_assets", r"brand|colou?r|logo file|font"),
    ("integrations", r"payment|integration|gateway|api|sms|maps?"), ("approved_scope", r"approv"), ("changes", r"change|adjust|fix"),
    ("next_step", r"next step"),
]


def _field_for(p: dict, open_fields: set[str]) -> str | None:
    key = str(p.get("field") or "").strip()
    if key in open_fields:
        return key
    label = str(p.get("label", "")).lower()
    for f, pat in FIELD_HINTS:
        if f in open_fields and re.search(pat, label):
            return f
    return None


def merge_ai(text: str, proposals: dict, items: list[dict]) -> tuple[list[dict], int]:
    """Keep AI proposals only when their quote is found in the request.
    A proposal that settles a checklist item the rules left Missing fills that item."""
    taken = [(q["start"], q["end"]) for it in items for q in it["quotes"]]
    # an Unclear point may sit inside a confirmed phrase ("cinematic" in "cinematic brand film"),
    # so for Unclear proposals only spans already marked Unclear count as covered
    taken_unclear = [(q["start"], q["end"]) for it in items if it["status"] == "unclear" for q in it["quotes"]]
    by_field = {it["field"]: it for it in items if it["kind"] == "field"}
    known = " ".join(it["label"].lower() for it in items)
    added, dropped = [], 0
    for n, p in enumerate(proposals.get("items", [])):
        status = str(p.get("status", "")).lower()
        if status not in ("confirmed", "unclear"):
            dropped += 1
            continue
        span = find_span(text, str(p.get("quote", "")))
        if not span:
            dropped += 1  # the AI quoted words the client never wrote
            continue
        field_hint = str(p.get("field", "")).strip().lower()
        if field_hint == "conflict":
            if status != "unclear" or any(it["kind"] == "conflict" for it in items + [a for a in added if a]):
                continue  # one clash note is enough; rules already found one
            added.append({
                "id": f"ai-conflict-{n}", "kind": "conflict", "field": None, "status": "unclear",
                "label": _nice(str(p.get("label", "Parts of the request clash")))[:80],
                "quotes": [_quote(text, *span)], "note": "Found by AI; the quote was checked against the message.",
                "question": str(p.get("question") or "")[:200] or "Which matters more here?",
                "options": [], "priority": 0, "source": "ai",
            })
            continue
        if any(_overlaps(span, t) for t in (taken_unclear if status == "unclear" else taken)):
            continue  # already covered by a rule
        taken.append(span)
        if status == "unclear":
            taken_unclear.append(span)
        open_fields = {k for k, it in by_field.items() if it["status"] == "missing" and k != "features"}
        f = _field_for(p, open_fields)
        if f:
            it = by_field[f]
            it.update(status=status, quotes=[_quote(text, *span)], source="ai",
                      note="Found by AI; the quote was checked against the message.",
                      question=it["question"] if status == "unclear" else None)
            added.append(None)  # counted as kept, but it updates an existing item
            continue
        added.append({
            "id": f"ai-{n}", "kind": "ai", "field": None, "status": status,
            "label": _nice(str(p.get("label", "AI finding")))[:80],
            "quotes": [_quote(text, *span)], "note": "",
            "question": (str(p.get("question") or "")[:200] or None) if status == "unclear" else None,
            "options": [], "priority": 2, "source": "ai",
        })
    for n, m in enumerate(proposals.get("missing", [])[:4]):
        label = _nice(str(m.get("label", "")).strip())[:80]
        words = {w for w in re.findall(r"[a-z]{4,}", label.lower())}
        if not label or any(w in known for w in words):
            continue
        added.append({
            "id": f"ai-missing-{n}", "kind": "ai", "field": None, "status": "missing",
            "label": label, "quotes": [], "note": "",
            "question": str(m.get("question") or "")[:200] or None,
            "options": [], "priority": 3, "source": "ai",
        })
    kept = len(added)  # includes proposals that filled an existing checklist item
    return [a for a in added if a], dropped, kept


def segments(text: str, items: list[dict]) -> list[dict]:
    """Split the request into pieces, each tagged with the strongest label on it."""
    rank = {"conflict": 3, "unclear": 2, "confirmed": 1}
    marks = []
    for it in items:
        cls = "conflict" if it["kind"] == "conflict" else it["status"]
        for q in it["quotes"]:
            if q.get("source", "request") == "request" and cls in rank:
                marks.append((q["start"], q["end"], cls, it["id"]))
    cuts = sorted({0, len(text), *(m[0] for m in marks), *(m[1] for m in marks)})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        cover = [m for m in marks if m[0] <= a and m[1] >= b]
        cls = max((m[2] for m in cover), key=rank.get) if cover else None
        piece = {"text": text[a:b], "cls": cls, "ids": [m[3] for m in cover]}
        if out and out[-1]["cls"] is None and cls is None:
            out[-1]["text"] += piece["text"]
        else:
            out.append(piece)
    return out


# --------------------------------------------------------------------------
# public API
# --------------------------------------------------------------------------

def _custom_items(text: str, custom: dict | None, source: str = "request") -> tuple[list[dict], list[dict]]:
    """The freelancer's own checklist items and vague words."""
    fields, vague = [], []
    custom = custom or {}
    for n, f in enumerate(custom.get("fields", [])[:15]):
        pats = [re.compile(r"\b" + re.escape(k.strip()) + r"\b", re.I) for k in f.get("keywords", [])[:10] if k.strip()]
        spans = _matches(pats, text)
        fields.append({
            "id": f"custom-{n}", "kind": "field", "field": f"custom_{n}",
            "status": "confirmed" if spans else "missing", "label": str(f.get("label", ""))[:40] or "My checklist item",
            "quotes": [_quote(text, a, b, source) for a, b in spans], "note": "Your own checklist item.",
            "question": None if spans else (str(f.get("question", ""))[:200] or None),
            "options": [], "priority": 2, "source": "rules" if source == "request" else source,
        })
    for n, v in enumerate(custom.get("vague", [])[:30]):
        word = str(v.get("word", "")).strip()[:40]
        if not word:
            continue
        spans = [(m.start(), m.end()) for m in re.finditer(r"\b" + re.escape(word) + r"\b", text, re.I)]
        if spans:
            vague.append({
                "id": f"cvague-{n}", "kind": "vague", "field": None, "status": "unclear",
                "label": f"“{word}” (your word list)", "quotes": [_quote(text, *s) for s in spans], "note": "",
                "question": str(v.get("question", ""))[:200] or f"What exactly do you mean by “{word}”?",
                "options": [], "priority": 2, "source": "rules",
            })
    return fields, vague


def _rule_items(text: str, ptype: str, type_span, custom: dict | None) -> list[dict]:
    """Everything the rules find for one project type (no AI)."""
    spec = rules.PROJECT_TYPES.get(ptype)
    field_keys = spec["fields"] if spec else rules.GENERAL_FIELDS

    items: list[dict] = []
    if type_span:
        s = _type_quote(text, type_span)
        items.append({
            "id": "project", "kind": "project", "field": None, "status": "confirmed",
            "label": f"Project: {spec['label'] if spec else 'General project'}", "quotes": [_quote(text, *s)], "note": "",
            "question": None, "options": [], "priority": 9, "source": "rules",
        })

    features = find_features(text)
    for key in field_keys:
        if key == "features":
            items.append({
                "id": "field-features", "kind": "field", "field": "features",
                "status": "confirmed" if features else "missing",
                "label": rules.FIELDS["features"].label, "quotes": [],
                "note": f"{len(features)} named in the request" if features else "",
                "question": None if features else rules.FIELDS["features"].question,
                "options": [], "priority": 1, "source": "rules",
            })
        else:
            items.append(check_field(key, text))
    c_fields, c_vague = _custom_items(text, custom)
    items.extend(c_fields)
    items.extend(features)

    # a vague phrase inside an approval ("most of it is correct") is still worth asking about
    taken = [(q["start"], q["end"]) for it in items if it["kind"] == "field" and it["field"] != "approved_scope" for q in it["quotes"]]
    items.extend(find_vague(text, taken))
    items.extend(v for v in c_vague if not any(_overlaps((q["start"], q["end"]), t) for q in v["quotes"] for t in taken))
    items.extend(find_conflicts(text))
    items.extend(find_changes(text))

    # words the user told RedPen to stop flagging
    ignore = {str(w).strip().lower() for w in (custom or {}).get("ignore", [])[:50] if str(w).strip()}
    if ignore:
        items = [it for it in items if not (it["kind"] == "vague" and all(q["text"].lower() in ignore for q in it["quotes"]))]

    return items


def analyse(raw: str, use_ai: bool = True, ai_fn: Callable[[str], tuple[dict | None, str | None]] | None = None,
            custom: dict | None = None, force_type: str | None = None) -> dict:
    text, hidden = mask(raw.strip()[:MAX_CHARS])
    ptype, type_span = detect_type(text)
    if force_type and force_type != ptype and (force_type in rules.PROJECT_TYPES or force_type == "general"):
        ptype = force_type  # the user corrected the project type
        m = rules.PROJECT_TYPES[ptype]["pattern"].search(text) if ptype in rules.PROJECT_TYPES else None
        type_span = (m.start(), m.end()) if m else None
    items = _rule_items(text, ptype, type_span, custom)

    ai = {"used": False, "kept": 0, "dropped": 0, "error": None, "model": None}
    if use_ai and (ai_fn or llm.is_configured()):
        proposals, error = (ai_fn or llm.extract)(text)
        if proposals:
            # The AI may correct the project type, but only with a quote that is really in the message.
            pt = proposals.get("project_type") or {}
            new_type = str(pt.get("key", "")).strip().lower() if isinstance(pt, dict) else ""
            span = find_span(text, str(pt.get("quote", ""))) if isinstance(pt, dict) else None
            if (not force_type and new_type != ptype and span
                    and (new_type in rules.PROJECT_TYPES or new_type == "general")):
                ai["type_from"] = ptype
                ptype, type_span = new_type, span
                items = _rule_items(text, ptype, type_span, custom)
                for it in items:
                    if it["kind"] == "project":
                        it.update(source="ai", note="Project type suggested by AI; the quote was checked against the message.")
            added, dropped, kept = merge_ai(text, proposals, items)
            items.extend(added)
            ai.update(used=True, kept=kept, dropped=dropped, model=proposals.get("model"))
        else:
            ai["error"] = error

    spec = rules.PROJECT_TYPES.get(ptype)
    fields = [it for it in items if it["kind"] == "field"]
    confirmed = sum(it["status"] == "confirmed" for it in fields)
    return {
        "text": text,
        "hidden": hidden,
        "project_type": {"key": ptype, "label": spec["label"] if spec else "General project"},
        "items": items,
        "segments": segments(text, items),
        "readiness": {"confirmed": confirmed, "total": len(fields),
                      "score": round(100 * confirmed / len(fields)) if fields else 0},
        "ai": ai,
    }


def analyse_reply(raw: str, project_type: str, custom: dict | None = None) -> dict:
    """Read the client's answer and report which checklist fields it settles."""
    text, hidden = mask(raw.strip()[:MAX_CHARS])
    spec = rules.PROJECT_TYPES.get(project_type)
    keys = [k for k in (spec["fields"] if spec else rules.GENERAL_FIELDS) if k != "features"]
    updates = [f for f in (check_field(k, text, source="reply") for k in keys) if f["status"] != "missing"]
    updates += [f for f in _custom_items(text, custom, source="reply")[0] if f["status"] != "missing"]
    return {"text": text, "hidden": hidden, "fields": updates, "features": find_features(text, source="reply")}
