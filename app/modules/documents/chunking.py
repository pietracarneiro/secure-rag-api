"""Corta o texto das paginas em pedacos (chunks) com sobreposicao (overlap)."""

from dataclasses import dataclass

from app.modules.documents.extraction import Page

# Em caracteres. Estimativa para ficar abaixo de ~230 tokens por chunk.
CHUNK_SIZE = 600
CHUNK_OVERLAP = 100

# Onde preferimos cortar, do melhor para o pior.
SEPARATORS = (("\n\n",), (". ", "! ", "? "), (" ",))


@dataclass(frozen=True)
class Chunk:
    index: int  # posicao do chunk no documento, comecando em 0
    page_number: int | None
    content: str


def _find_cut(text: str, start: int, end: int) -> int:
    """Escolhe onde terminar o chunk, olhando a segunda metade da janela."""
    middle = start + (end - start) // 2
    for group in SEPARATORS:
        # rfind devolve a ultima ocorrencia, ou -1 se nao houver
        positions = [(text.rfind(sep, middle, end), len(sep)) for sep in group]
        position, length = max(positions)
        if position != -1:
            return position + length
    return end  # nenhum separador: corta no limite


def split_text(
    text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP
) -> list[str]:
    if not 0 <= overlap < size // 2:
        raise ValueError("O overlap precisa ser menor que metade do tamanho.")

    pieces = []
    start = 0
    while start < len(text):
        end = start + size
        end = len(text) if end >= len(text) else _find_cut(text, start, end)
        pieces.append(text[start:end].strip())
        if end == len(text):
            break

        # Volta "overlap" caracteres e avanca ate o inicio de uma palavra.
        start = end - overlap
        while start < end and not text[start - 1].isspace():
            start += 1

    return [piece for piece in pieces if piece]


def chunk_pages(pages: list[Page]) -> list[Chunk]:
    """Corta cada pagina separadamente, para o chunk ter uma unica pagina."""
    pieces = [(page.number, piece) for page in pages for piece in split_text(page.text)]
    return [
        Chunk(index=index, page_number=number, content=content)
        for index, (number, content) in enumerate(pieces)
    ]
