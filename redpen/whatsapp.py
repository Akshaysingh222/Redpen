"""Read an exported WhatsApp chat (.txt) and pull out each person's messages.

Freelancers usually get requests on WhatsApp. Exporting the chat and
dropping it into RedPen lets them review only what the client wrote.
Handles Android ("12/08/26, 7:15 pm - Ravi: hi") and iPhone
("[12/08/26, 7:15:02 PM] Ravi: hi") export formats.
"""

from __future__ import annotations

import re

LINE = re.compile(
    r"^‎?\[?(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}),?\s+(\d{1,2}:\d{2}(?::\d{2})?(?:\s?[apAP]\.?\s?[mM]\.?)?)\]?\s*[-–]?\s*([^:]{1,60}?):\s(.*)$"
)
SKIP = re.compile(
    r"<media omitted>|<attached:|image omitted|video omitted|sticker omitted|audio omitted|"
    r"this message was deleted|messages and calls are end-to-end encrypted|missed (?:voice|video) call",
    re.I,
)


def parse(chat: str) -> dict:
    """Return {"senders": [{"name", "count", "chars"}], "messages": {name: [text, ...]}}."""
    messages: dict[str, list[str]] = {}
    current: str | None = None
    for raw in chat.splitlines():
        line = raw.strip().lstrip("‎")
        if not line:
            continue
        m = LINE.match(line)
        if m:
            name, text = m.group(3).strip(), m.group(4).strip()
            current = name
            if not SKIP.search(text):
                messages.setdefault(name, []).append(text)
            else:
                messages.setdefault(name, [])
        elif current and not SKIP.search(line):
            # continuation of a multi-line message
            if messages.get(current):
                messages[current][-1] += "\n" + line
            else:
                messages.setdefault(current, []).append(line)
    senders = sorted(
        ({"name": n, "count": len(ms), "chars": sum(len(x) for x in ms)} for n, ms in messages.items() if ms),
        key=lambda s: -s["chars"],
    )
    return {"senders": senders, "messages": {n: ms for n, ms in messages.items() if ms}}


def from_zip(data: bytes) -> str:
    """iPhone exports a .zip holding _chat.txt (and maybe media). Return the chat text.
    Reads at most 2 MB of text, so a huge or malicious zip can't exhaust memory."""
    import io
    import zipfile

    with zipfile.ZipFile(io.BytesIO(data)) as z:
        txts = [i for i in z.infolist() if i.filename.lower().endswith(".txt") and not i.is_dir()]
        if not txts:
            raise ValueError("No chat .txt file inside this zip.")
        best = next((i for i in txts if i.filename.split("/")[-1].lower() == "_chat.txt"), max(txts, key=lambda i: i.file_size))
        with z.open(best) as f:
            raw = f.read(2_000_000)
    return raw.decode("utf-8", errors="replace")
