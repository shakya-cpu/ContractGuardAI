"""Playbook text extraction, provenance-aware chunking, and development embeddings."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from docx import Document
from pypdf import PdfReader


@dataclass(frozen=True)
class ExtractedSection:
    title: str
    text: str
    source_page: int | None = None


class EmbeddingProvider(Protocol):
    name: str

    def embed(self, text: str) -> list[float]: ...


class DevelopmentHashEmbeddingProvider:
    """Deterministic local vectors for development only; these are not semantic embeddings."""

    name = "development-hash-v1"
    dimensions = 384

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = re.findall(r"[\w'-]+", text.lower())
        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            value = int.from_bytes(digest, "big")
            index = value % self.dimensions
            vector[index] += 1.0 if value & (1 << 63) else -1.0
        norm = math.sqrt(sum(component * component for component in vector))
        return [component / norm for component in vector] if norm else vector


class OpenAIEmbeddingProvider:
    """Semantic embeddings from OpenAI using the database's configured vector size."""

    def __init__(self, api_key: str, model: str = "text-embedding-3-small", dimensions: int = 384) -> None:
        if not api_key:
            raise ValueError("Configure OPENAI_API_KEY before using the OpenAI embedding provider")
        if dimensions != 384:
            raise ValueError("The current database schema requires 384-dimensional embeddings")
        from openai import OpenAI

        self.name = f"openai:{model}:{dimensions}"
        self.model = model
        self.dimensions = dimensions
        self.client = OpenAI(api_key=api_key, timeout=30.0, max_retries=2)

    def embed(self, text: str) -> list[float]:
        response = self.client.embeddings.create(
            model=self.model,
            input=text,
            dimensions=self.dimensions,
            encoding_format="float",
        )
        vector = response.data[0].embedding
        if len(vector) != self.dimensions:
            raise ValueError(f"Embedding provider returned {len(vector)} values; expected {self.dimensions}")
        return vector


def extract_sections(path: Path, file_type: str) -> list[ExtractedSection]:
    if file_type == "pdf":
        document = PdfReader(path, strict=False)
        sections = [ExtractedSection(f"Page {index + 1}", page.extract_text() or "", index + 1) for index, page in enumerate(document.pages)]
    elif file_type == "docx":
        document = Document(path)
        sections = []
        current_title = "Document"
        current_lines: list[str] = []
        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if not text:
                continue
            style_name = paragraph.style.name if paragraph.style is not None else ""
            if style_name.lower().startswith("heading"):
                if current_lines:
                    sections.append(ExtractedSection(current_title, "\n\n".join(current_lines)))
                    current_lines = []
                current_title = text[:500]
            else:
                current_lines.append(text)
        if current_lines:
            sections.append(ExtractedSection(current_title, "\n\n".join(current_lines)))
    else:
        raw = path.read_text(encoding="utf-8-sig")
        sections = _extract_markdown(raw) if file_type == "md" else _extract_plain_text(raw)

    cleaned = [ExtractedSection(section.title[:500] or "Document", _normalize_text(section.text), section.source_page) for section in sections]
    cleaned = [section for section in cleaned if section.text]
    if not cleaned:
        raise ValueError("No searchable text was found in this document. Scanned PDFs need OCR before extraction.")
    return cleaned


def _extract_markdown(raw: str) -> list[ExtractedSection]:
    sections: list[ExtractedSection] = []
    title = "Document"
    body: list[str] = []
    for line in raw.splitlines():
        match = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if match:
            if body:
                sections.append(ExtractedSection(title, "\n".join(body)))
                body = []
            title = match.group(1).strip()[:500]
        else:
            body.append(line)
    if body:
        sections.append(ExtractedSection(title, "\n".join(body)))
    return sections


def _extract_plain_text(raw: str) -> list[ExtractedSection]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", raw) if part.strip()]
    return [ExtractedSection("Document", "\n\n".join(paragraphs))]


def _normalize_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, max_chars: int = 1200, overlap_chars: int = 160) -> list[str]:
    if max_chars <= 0 or overlap_chars < 0 or overlap_chars >= max_chars:
        raise ValueError("Chunk size must be positive and overlap must be smaller than chunk size")
    remaining = text.strip()
    chunks: list[str] = []
    while remaining:
        if len(remaining) <= max_chars:
            chunks.append(remaining)
            break
        split_at = max(remaining.rfind("\n", 0, max_chars + 1), remaining.rfind(" ", 0, max_chars + 1))
        if split_at < max_chars // 2:
            split_at = max_chars
        piece = remaining[:split_at].strip()
        if piece:
            chunks.append(piece)
        next_start = max(1, split_at - overlap_chars)
        while next_start < len(remaining) and remaining[next_start].isspace():
            next_start += 1
        remaining = remaining[next_start:]
    return chunks
