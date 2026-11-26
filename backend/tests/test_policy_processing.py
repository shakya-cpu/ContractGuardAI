from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.services.policy_processing import DevelopmentHashEmbeddingProvider, OpenAIEmbeddingProvider, chunk_text, extract_sections


def test_markdown_sections_keep_heading_and_chunk_provenance(tmp_path: Path) -> None:
    source = tmp_path / "policy.md"
    source.write_text("# Confidentiality\nProtect confidential information.\n\n## Exceptions\nPublic information is excluded.", encoding="utf-8")

    sections = extract_sections(source, "md")

    assert [(section.title, section.text) for section in sections] == [
        ("Confidentiality", "Protect confidential information."),
        ("Exceptions", "Public information is excluded."),
    ]


def test_pdf_extraction_preserves_page_numbers(tmp_path: Path) -> None:
    source = tmp_path / "policy.pdf"
    writer = PdfWriter()
    for content in ("Confidential information must remain protected.", "Liability is capped at fees paid."):
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({content}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    with source.open("wb") as output:
        writer.write(output)

    sections = extract_sections(source, "pdf")

    assert [section.source_page for section in sections] == [1, 2]
    assert "protected" in sections[0].text


def test_docx_extraction_groups_content_under_heading(tmp_path: Path) -> None:
    source = tmp_path / "policy.docx"
    document = Document()
    document.add_heading("Limitation of Liability", level=1)
    document.add_paragraph("Cap direct damages at the fees paid in the prior year.")
    document.save(source)

    sections = extract_sections(source, "docx")

    assert sections[0].title == "Limitation of Liability"
    assert "prior year" in sections[0].text
    assert sections[0].source_page is None


def test_chunking_is_deterministic_and_keeps_overlap() -> None:
    text = "alpha " * 500
    chunks = chunk_text(text, max_chars=100, overlap_chars=20)

    assert len(chunks) > 1
    assert all(len(chunk) <= 100 for chunk in chunks)
    assert chunks == chunk_text(text, max_chars=100, overlap_chars=20)
    assert chunks[0][-10:] in chunks[1]


def test_development_embedding_is_normalized_and_deterministic() -> None:
    provider = DevelopmentHashEmbeddingProvider()
    first = provider.embed("keep confidential information secure")
    second = provider.embed("keep confidential information secure")

    assert len(first) == 384
    assert first == second
    assert sum(value * value for value in first) == pytest.approx(1.0)


def test_openai_embedding_uses_configured_dimensions(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []

    class FakeOpenAI:
        def __init__(self, **_kwargs: object) -> None:
            self.embeddings = SimpleNamespace(create=self.create)

        def create(self, **kwargs: object) -> object:
            calls.append(kwargs)
            return SimpleNamespace(data=[SimpleNamespace(embedding=[0.1] * 384)])

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=FakeOpenAI))
    provider = OpenAIEmbeddingProvider("test-key")

    result = provider.embed("confidentiality clause")

    assert len(result) == 384
    assert calls[0]["model"] == "text-embedding-3-small"
    assert calls[0]["dimensions"] == 384


def test_openai_embedding_requires_key() -> None:
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAIEmbeddingProvider("")
