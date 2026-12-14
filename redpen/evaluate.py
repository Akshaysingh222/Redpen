"""Score the rule engine against the hand-labelled test set.

Every number on the Results page is computed here, live, from testset.json.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .engine import analyse

TESTSET = Path(__file__).with_name("testset.json")


def _check(kind: str, label: str, expected, got, ok: bool) -> dict:
    return {"kind": kind, "label": label, "expected": expected, "got": got, "ok": ok}


def score_case(case: dict, use_ai: bool = False) -> dict:
    r = analyse(case["text"], use_ai=use_ai)
    items = r["items"]
    checks = []

    checks.append(_check("type", "Project type", case["type"], r["project_type"]["key"], r["project_type"]["key"] == case["type"]))

    by_field = {i["field"]: i for i in items if i["kind"] == "field"}
    for key, want in case.get("fields", {}).items():
        got = by_field.get(key, {}).get("status", "not checked")
        label = by_field.get(key, {}).get("label", key)
        checks.append(_check("field", label, want, got, got == want))

    vague_quotes = " | ".join(q["text"].lower() for i in items if i["kind"] in ("vague", "field", "ai") and i["status"] == "unclear" for q in i["quotes"])
    for term in case.get("vague", []):
        found = term.lower() in vague_quotes
        checks.append(_check("vague", f"Flags “{term}”", "flagged", "flagged" if found else "not flagged", found))

    n_conf = sum(i["kind"] == "conflict" for i in items)
    want_conf = case.get("conflicts", 0)
    checks.append(_check("conflict", "Contradictions", want_conf, n_conf, n_conf == want_conf))

    feats = {i["label"] for i in items if i["kind"] == "feature"}
    for f in case.get("features", []):
        checks.append(_check("feature", f"Finds “{f}”", "found", "found" if f in feats else "not found", f in feats))

    # quote integrity: every quote must be the client's exact words
    quotes = [q for i in items for q in i["quotes"]]
    exact = sum(r["text"][q["start"]:q["end"]] == q["text"] for q in quotes)

    flags = sum(i["status"] == "unclear" for i in items)

    # Precision and recall on problems (unclear, missing, vague words, clashes).
    # Recall: labelled problems RedPen caught. Precision: flags RedPen raised that the labels
    # call a problem; a flag on something labelled fine (or on a clean request) is a false flag.
    # Flags on things the labels say nothing about are not counted either way.
    problem_checks = [c for c in checks if c["kind"] in ("field", "vague", "conflict")
                      and (c["expected"] in ("unclear", "missing", "flagged") or (c["kind"] == "conflict" and c["expected"]))]
    p_caught = sum(c["ok"] for c in problem_checks)
    fields_want = case.get("fields", {})
    terms = [t.lower() for t in case.get("vague", [])]
    right = wrong = 0
    for i in items:
        if i["status"] != "unclear" or i["kind"] == "project":
            continue
        qs = " ".join(q["text"].lower() for q in i["quotes"])
        if case.get("clean"):
            wrong += 1
        elif i["kind"] == "conflict":
            right += 1 if case.get("conflicts", 0) else 0
            wrong += 0 if case.get("conflicts", 0) else 1
        elif any(t in qs for t in terms):
            right += 1
        elif i.get("field") in fields_want:
            if fields_want[i["field"]] == "unclear":
                right += 1
            else:
                wrong += 1
    return {
        "id": case["id"], "source": case["source"], "text": r["text"], "clean": bool(case.get("clean")), "ai": r["ai"],
        "set": case.get("set", "built"),
        "checks": checks, "passed": sum(c["ok"] for c in checks), "total": len(checks),
        "quotes": len(quotes), "exact_quotes": exact, "flags": flags,
        "problems": len(problem_checks), "problems_caught": p_caught, "flags_right": right, "flags_wrong": wrong,
    }


def wilson(k: int, n: int, z: float = 1.96) -> list[int]:
    """95% range for a success rate k/n (Wilson score interval), in whole percent."""
    if not n:
        return [0, 0]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return [round(100 * max(0, c - h)), round(100 * min(1, c + h))]


def _summary(cases: list[dict]) -> dict:
    clean = [c for c in cases if c["clean"]]
    by_kind: dict[str, list[int]] = {}
    for c in cases:
        for ch in c["checks"]:
            k = by_kind.setdefault(ch["kind"], [0, 0])
            k[0] += ch["ok"]
            k[1] += 1
    return {
        "requests": len(cases),
        "checks_passed": sum(c["passed"] for c in cases),
        "checks_total": sum(c["total"] for c in cases),
        "range95": wilson(sum(c["passed"] for c in cases), sum(c["total"] for c in cases)),
        "recall": [sum(c["problems_caught"] for c in cases), sum(c["problems"] for c in cases)],
        "precision": [sum(c["flags_right"] for c in cases), sum(c["flags_right"] + c["flags_wrong"] for c in cases)],
        "quotes_exact": sum(c["exact_quotes"] for c in cases),
        "quotes_total": sum(c["quotes"] for c in cases),
        "clean_requests": len(clean),
        "false_alarms": sum(c["flags"] for c in clean),
        "by_kind": {k: {"passed": v[0], "total": v[1]} for k, v in by_kind.items()},
    }


@lru_cache(maxsize=1)
def results() -> dict:
    data = json.loads(TESTSET.read_text(encoding="utf-8"))
    cases = [score_case(c) for c in data["cases"]]
    return {
        "about": data["about"],
        "cases": cases,
        "built": _summary([c for c in cases if c["set"] == "built"]),
        "held_out": _summary([c for c in cases if c["set"] == "held_out"]),
        "testers": _summary([c for c in cases if c["set"] == "testers"]),
        "fresh": _summary([c for c in cases if c["set"] == "fresh"]),
        "final": _summary([c for c in cases if c["set"] == "final"]),
    }


REPLYSET = Path(__file__).with_name("replyset.json")


@lru_cache(maxsize=1)
def reply_results() -> dict:
    """Client-reply loop: does a reply settle the right open decisions?"""
    from .engine import analyse_reply
    cases = []
    for c in json.loads(REPLYSET.read_text(encoding="utf-8")):
        got = {f["field"]: f["status"] for f in analyse_reply(c["reply"], c["type"])["fields"]}
        checks = [{"field": k, "expected": v, "got": got.get(k, "missing"), "ok": got.get(k, "missing") == v} for k, v in c["expect"].items()]
        cases.append({"id": c["id"], "reply": c["reply"], "checks": checks})
    passed = sum(ch["ok"] for c in cases for ch in c["checks"])
    total = sum(len(c["checks"]) for c in cases)
    return {"conversations": len(cases), "passed": passed, "total": total, "cases": cases}


def score_one(case_id: str, use_ai: bool) -> dict:
    """Score one test case, optionally with the AI on (used by the Results page)."""
    data = json.loads(TESTSET.read_text(encoding="utf-8"))
    case = next((c for c in data["cases"] if c["id"] == case_id), None)
    if case is None:
        raise KeyError(case_id)
    return score_case(case, use_ai=use_ai)


# --- privacy leak test --------------------------------------------------------
# Personal and payment details are planted in real-looking requests. Every prompt
# that would be sent to the AI is built exactly as llm.request_body builds it and
# searched for each planted value (also with spaces and dashes removed).
PLANTS = [
    ("email", "Mail the invoice to riya.sharma@gmail.com"),
    ("mobile", "Call me on +91 98450 12345"),
    ("landline", "Office number 080-4123-5678"),
    ("UPI ID", "Pay the advance to riya.s@okaxis"),
    ("PAN", "My PAN is ABCPS1234K for the bill"),
    ("Aadhaar", "Aadhaar 2345 6789 0123 for KYC"),
    ("card", "Use card 4111 1111 1111 1111"),
    ("bank account", "A/c no: 50100234567891, IFSC HDFC0001234"),
]


@lru_cache(maxsize=1)
def privacy_results() -> dict:
    from . import engine, llm
    data = json.loads(TESTSET.read_text(encoding="utf-8"))
    bases = [c["text"] for c in data["cases"] if c.get("set") == "fresh"][:9]
    prompts, planted, leaks = [], 0, []
    for k, (kind, sentence) in enumerate(PLANTS):
        for j in range(3):                       # each detail planted in 3 different requests
            text = bases[(k + j * 3) % len(bases)] + " " + sentence + "."
            captured = []
            engine.analyse(text, ai_fn=lambda t: (captured.append(t), ({"items": [], "missing": []}, None))[1])
            body = json.dumps(llm.request_body(captured[0]), ensure_ascii=False)
            prompts.append(body)
            planted += 1
            secret = re.findall(r"[\w.+-]+@[\w.-]+|[A-Z]{4,5}\d[\dA-Z]{4,6}|\+?\d[\d -]{7,}\d", sentence)
            flat = re.sub(r"[\s-]", "", body)
            for s_ in secret:
                if s_ in body or re.sub(r"[\s-]", "", s_) in flat:
                    leaks.append({"kind": kind, "value": s_})
    return {"kinds": [k for k, _ in PLANTS], "planted": planted, "prompts": len(prompts), "leaks": len(leaks), "leaked": leaks}
