import pytest
from pypdf import PdfWriter

from app.modules.documents.extraction import ExtractionError, clean_text, extract_pages


def make_text_pdf(text: str) -> bytes:
    """Monta um PDF minimo de uma pagina. Use apenas texto sem acentos."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    pdf = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (number, body)

    xref_position = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    pdf += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1)
    pdf += b"startxref\n%d\n%%%%EOF" % xref_position
    return pdf


def test_clean_text_joins_broken_lines_and_keeps_paragraphs():
    dirty = "Este docu-\nmento   foi\nquebrado.\r\n\r\n\r\nSegundo paragrafo."

    assert clean_text(dirty) == "Este documento foi quebrado.\n\nSegundo paragrafo."


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
def test_txt_keeps_accents(tmp_path, encoding):
    path = tmp_path / "doc.txt"
    path.write_bytes("Ação, informação e você.".encode(encoding))

    pages = extract_pages(path)

    assert pages[0].text == "Ação, informação e você."
    assert pages[0].number is None


def test_pdf_with_text_returns_page_number(tmp_path):
    path = tmp_path / "doc.pdf"
    path.write_bytes(make_text_pdf("O prazo e de 30 dias."))

    pages = extract_pages(path)

    assert [(page.number, page.text) for page in pages] == [(1, "O prazo e de 30 dias.")]


def test_pdf_without_text_is_rejected(tmp_path):
    # Pagina em branco: para a extracao, e o mesmo que um PDF escaneado.
    path = tmp_path / "escaneado.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(path)

    with pytest.raises(ExtractionError, match="texto extraível"):
        extract_pages(path)


def test_corrupted_pdf_is_rejected(tmp_path):
    path = tmp_path / "quebrado.pdf"
    path.write_bytes(b"isto nao e um PDF")

    with pytest.raises(ExtractionError, match="ler o PDF"):
        extract_pages(path)
