"""Transforma um arquivo .txt ou .pdf em texto limpo."""

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


class ExtractionError(Exception):
    """Falha de extracao. A mensagem pode ser mostrada ao usuario."""


@dataclass(frozen=True)
class Page:
    number: int | None  # None para .txt, que nao tem paginas
    text: str


def clean_text(text: str) -> str:
    """Remove sujeira, mantendo a separacao entre paragrafos."""
    text = unicodedata.normalize("NFC", text)  # acento e letra viram um so caractere
    text = text.replace("\x00", "")  # o Postgres nao aceita este caractere
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # "docu-\nmento" vira "documento"
    text = re.sub(r"(\w)-\n([a-zà-ÿ])", r"\1\2", text)

    paragraphs = re.split(r"\n\s*\n", text)  # linha em branco separa paragrafos
    # split() sem argumentos quebra em qualquer espaco ou quebra de linha
    paragraphs = [" ".join(paragraph.split()) for paragraph in paragraphs]
    return "\n\n".join(paragraph for paragraph in paragraphs if paragraph)


def _read_txt(path: Path) -> list[Page]:
    data = path.read_bytes()
    # utf-8-sig tambem remove o BOM; cp1252 e o padrao antigo do Windows
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return [Page(number=None, text=data.decode(encoding))]
        except UnicodeDecodeError:
            continue
    raise ExtractionError("Não foi possível ler a codificação do arquivo de texto.")


def _read_pdf(path: Path) -> list[Page]:
    try:
        reader = PdfReader(path)
        return [
            Page(number=number, text=page.extract_text())
            for number, page in enumerate(reader.pages, start=1)
        ]
    except Exception as error:  # um PDF invalido pode gerar varios tipos de erro
        raise ExtractionError("Não foi possível ler o PDF.") from error


def extract_pages(path: Path) -> list[Page]:
    """Devolve as paginas que tem texto, ja limpas."""
    reader = _read_pdf if path.suffix.lower() == ".pdf" else _read_txt
    pages = [Page(page.number, clean_text(page.text)) for page in reader(path)]
    pages = [page for page in pages if page.text]

    if not pages:
        raise ExtractionError("O documento não tem texto extraível.")
    return pages
