from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pymupdf
from docx import Document
from docx.table import Table

MAX_DOCUMENT_BYTES = 10 * 1024**2


def extract(name: str, raw: bytes) -> str:
    if any(ch in name for ch in ("/", "\\", ":", "\x00")) or len(name) > 255:
        raise ValueError("Tên tệp không hợp lệ.")
    if not 0 < len(raw) <= MAX_DOCUMENT_BYTES:
        raise ValueError("Tệp rỗng hoặc vượt 10 MB.")
    ext = Path(name).suffix.lower()
    if ext not in {".md", ".txt", ".docx", ".pdf"}:
        raise ValueError("Định dạng không hỗ trợ.")
    try:
        if ext == ".pdf":
            with pymupdf.open(stream=raw, filetype="pdf") as pdf:
                text = "\n".join(p.get_text() for p in pdf)
        elif ext == ".docx":
            with ZipFile(BytesIO(raw)) as archive:
                if sum(x.file_size for x in archive.infolist()) > 60 * 1024**2:
                    raise ValueError
            parts = []
            for block in Document(BytesIO(raw)).iter_inner_content():
                if isinstance(block, Table):
                    parts.extend(
                        " | ".join(c.text for c in r.cells) for r in block.rows
                    )
                else:
                    parts.append(block.text)
            text = "\n".join(parts)
        else:
            text = raw.decode("utf-8-sig")
        if "\x00" in text:
            raise ValueError
    except Exception:  # noqa: BLE001 - native PDF and OOXML parsers expose heterogeneous errors
        raise ValueError(
            "Không đọc được tệp. Kiểm tra định dạng, mã UTF-8 hoặc mật khẩu bảo vệ."
        ) from None
    text = "\n".join(line.rstrip() for line in text.splitlines()).strip()
    if not text:
        raise ValueError("Không có văn bản. PDF ảnh cần OCR trước khi tải lên.")
    return text


def chunks(text: str, limit=9000):
    """Prefer paragraph breaks without dropping any characters."""
    while len(text) > limit:
        pos = text.rfind("\n", limit // 2, limit)
        cut = pos + 1 if pos >= 0 else limit
        yield text[:cut]
        text = text[cut:]
    if text:
        yield text
