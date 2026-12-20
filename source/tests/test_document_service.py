from io import BytesIO

import pymupdf
import pytest
from docx import Document

from services.document_service import chunks, extract


def test_formats():
    buf = BytesIO()
    doc = Document()
    doc.add_paragraph("Hello")
    doc.add_table(1, 1).cell(0, 0).text = "Table"
    doc.save(buf)
    assert extract("a.docx", buf.getvalue()) == "Hello\nTable"
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((50, 50), "Hello")
        assert extract("a.pdf", pdf.tobytes()) == "Hello"
    for ext in ["md", "txt"]:
        assert extract("a." + ext, b"a\r\nb") == "a\nb"
    text = "a" * 15000 + "\n" + "b" * 30000
    assert "".join(chunks(text)) == text


@pytest.mark.parametrize(
    "name,raw",
    [("a.txt", b""), ("b.exe", b"1"), ("a.pdf", b"x"), ("a.md", b" " * 10485761)],
)
def test_invalid(name, raw):
    with pytest.raises(ValueError):
        extract(name, raw)
