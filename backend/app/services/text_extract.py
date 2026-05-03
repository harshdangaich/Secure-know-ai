from pathlib import Path

from docx import Document as DocxDocument
from pptx import Presentation
from pypdf import PdfReader


def extract_text(path: Path, mime_hint: str = "") -> str:
    suf = path.suffix.lower()
    if suf == ".pdf" or mime_hint.endswith("pdf"):
        reader = PdfReader(str(path))
        parts: list[str] = []
        for page in reader.pages:
            parts.append(page.extract_text() or "")
        return "\n".join(parts)
    if suf == ".docx" or "wordprocessingml" in mime_hint:
        doc = DocxDocument(str(path))
        return "\n".join(p.text for p in doc.paragraphs)
    if suf == ".pptx" or mime_hint.endswith("presentation"):
        prs = Presentation(str(path))
        out: list[str] = []
        for slide in prs.slides:
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text:
                    out.append(shape.text)
        return "\n".join(out)
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
