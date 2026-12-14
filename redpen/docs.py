"""Read the text of a Word (.docx) brief with the standard library only."""

from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def docx_text(data: bytes, limit: int = 20000) -> str:
    """Paragraphs and table cells of word/document.xml, one paragraph per line."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > 5_000_000:
                raise ValueError("That document is too big.")
            root = ElementTree.fromstring(z.read(info))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
        raise ValueError("That isn't a readable Word (.docx) file.")
    lines = []
    for p in root.iter(W + "p"):
        t = "".join(n.text or "" for n in p.iter() if n.tag in (W + "t",)) 
        t = re.sub(r"\s+", " ", t).strip()
        if t:
            lines.append(t)
    text = "\n".join(lines)[:limit]
    if not text.strip():
        raise ValueError("No text found in that document.")
    return text
