import pytest

from app.modules.documents.chunking import chunk_pages, split_text
from app.modules.documents.extraction import Page

# Palavras todas diferentes, para dar para conferir cortes e repeticoes.
WORDS = [f"palavra{number}" for number in range(300)]
TEXT = " ".join(WORDS)


def test_chunks_respect_the_maximum_size():
    chunks = split_text(TEXT, size=100, overlap=20)

    assert len(chunks) > 1
    assert all(len(chunk) <= 100 for chunk in chunks)


def test_chunks_do_not_split_words_or_lose_any():
    chunks = split_text(TEXT, size=100, overlap=20)

    found = {word for chunk in chunks for word in chunk.split()}
    assert found == set(WORDS)


def test_consecutive_chunks_overlap():
    chunks = split_text(TEXT, size=100, overlap=20)

    for previous, current in zip(chunks, chunks[1:]):
        assert current.split()[0] in previous.split()


def test_prefers_to_cut_at_the_end_of_a_sentence():
    text = "A" * 30 + " fim da frase. " + "B " * 40

    chunks = split_text(text, size=60, overlap=0)

    assert chunks[0].endswith("fim da frase.")


def test_word_longer_than_the_chunk_is_cut_and_does_not_loop():
    chunks = split_text("x" * 250, size=100, overlap=20)

    assert all(len(chunk) <= 100 for chunk in chunks)
    assert len(chunks) == 3


def test_empty_text_produces_no_chunks():
    assert split_text("") == []


def test_overlap_too_large_is_rejected():
    with pytest.raises(ValueError):
        split_text(TEXT, size=100, overlap=50)


def test_each_chunk_keeps_its_page_and_position():
    pages = [Page(number=1, text="Primeira pagina."), Page(number=3, text="Terceira.")]

    chunks = chunk_pages(pages)

    assert [(chunk.index, chunk.page_number) for chunk in chunks] == [(0, 1), (1, 3)]
