import io
import re

from docx import Document
from pypdf import PdfReader


def extract_text(filename: str, data: bytes) -> tuple[str, list[str]]:
    name = filename.lower()
    links: list[str] = []
    if name.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(data))
        pages = []
        for page in reader.pages:
            pages.append(page.extract_text() or "")
            for annot in page.get("/Annots") or []:
                obj = annot.get_object()
                uri = (obj.get("/A") or {}).get("/URI")
                if uri:
                    links.append(str(uri))
        text = "\n".join(pages)
    elif name.endswith(".docx"):
        doc = Document(io.BytesIO(data))
        text = "\n".join(p.text for p in doc.paragraphs)
    else:
        text = data.decode("utf-8", errors="ignore")
    links += re.findall(
        r"(?:https?://)?(?:www\.)?(?:github\.com|linkedin\.com/in|arxiv\.org/abs)/[\w\-./]+", text
    )
    links += re.findall(r"\b[\w\-]+\.(?:vercel\.app|netlify\.app|github\.io)\b", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text, sorted({link.rstrip(".,)") for link in links})
