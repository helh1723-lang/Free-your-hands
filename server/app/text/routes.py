from __future__ import annotations

from pathlib import Path

from docx import Document
from fastapi import APIRouter, Form, UploadFile
from pydantic import BaseModel

from app.shared.errors import FileTypeError
from app.text.service import clean_text

router = APIRouter(prefix="/api/text", tags=["text"])


class CleanTextRequest(BaseModel):
    text: str


@router.post("/clean")
def clean(payload: CleanTextRequest):
    text = clean_text(payload.text)
    return {"text": text, "length": len(text)}


@router.post("/extract")
async def extract_text(file: UploadFile | None = None, text: str | None = Form(default=None)):
    if text is not None:
        cleaned = clean_text(text)
        return {"text": cleaned, "length": len(cleaned)}
    if file is None:
        return {"text": "", "length": 0}
    suffix = Path(file.filename or "").suffix.lower()
    payload = await file.read()
    if suffix == ".txt":
        raw = payload.decode("utf-8", errors="ignore")
    elif suffix == ".docx":
        import io

        doc = Document(io.BytesIO(payload))
        raw = "\n".join(paragraph.text for paragraph in doc.paragraphs)
    else:
        raise FileTypeError("Only TXT and DOCX files are supported for text import.")
    cleaned = clean_text(raw)
    return {"text": cleaned, "length": len(cleaned)}
