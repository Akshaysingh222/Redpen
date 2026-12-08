"""Exact-quote matching.

RedPen's core rule: every Confirmed or Unclear item must point at words the
client actually wrote. These helpers find a quote inside the request and
return its character span, tolerating only differences in letter case,
repeated whitespace and curly vs straight quotes.
"""

from __future__ import annotations

_CHAR_MAP = {
    "’": "'", "‘": "'", "“": '"', "”": '"',
    "–": "-", "—": "-", " ": " ",
}


def _normalise(s: str) -> tuple[str, list[int]]:
    """Lower-case, unify quote marks, collapse whitespace.

    Returns the normalised string and, for each of its characters, the index
    of the character in ``s`` it came from.
    """
    out: list[str] = []
    index: list[int] = []
    prev_space = False
    for i, ch in enumerate(s):
        c = _CHAR_MAP.get(ch, ch).lower()
        if c.isspace():
            if prev_space:
                continue
            c = " "
            prev_space = True
        else:
            prev_space = False
        out.append(c)
        index.append(i)
    return "".join(out), index


def find_span(text: str, quote: str, start_at: int = 0) -> tuple[int, int] | None:
    """Return (start, end) of ``quote`` inside ``text``, or None if absent."""
    q = (quote or "").strip().strip("\"'“”‘’").strip()
    if len(q) < 2:
        return None
    norm_text, index = _normalise(text)
    norm_q, _ = _normalise(q)
    norm_q = norm_q.strip()
    # translate start_at (an index in text) into an index in norm_text
    norm_start = next((k for k, i in enumerate(index) if i >= start_at), len(index))
    pos = norm_text.find(norm_q, norm_start)
    if pos < 0:
        return None
    start = index[pos]
    end = index[pos + len(norm_q) - 1] + 1
    return start, end


def quote_exists(text: str, quote: str) -> bool:
    return find_span(text, quote) is not None
