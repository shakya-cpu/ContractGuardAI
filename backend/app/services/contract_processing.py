"""Rule-based contract clause segmentation and classification for the initial intake milestone."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from app.services.policy_processing import ExtractedSection


CLAUSE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("LIMITATION_OF_LIABILITY", re.compile(r"\b(limitation of liability|limit(?:ation)? of liability|liability cap|cap on liability|consequential damages)\b", re.I)),
    ("INDEMNIFICATION", re.compile(r"\b(indemnif(?:y|ication)|hold harmless|defend and indemnify)\b", re.I)),
    ("INTELLECTUAL_PROPERTY", re.compile(r"\b(intellectual propert|work product|ownership of inventions|license grant|copyright)\b", re.I)),
    ("CONFIDENTIALITY", re.compile(r"\b(confidentiality|confidential information|non.disclosure)\b", re.I)),
    ("DATA_PROTECTION", re.compile(r"\b(data protection|personal data|privacy|security incident|data breach|processing of data)\b", re.I)),
    ("AUTO_RENEWAL", re.compile(r"\b(auto(?:matic)?(?:ally)? renew|automatic renewal|renewal term|evergreen)\b", re.I)),
    ("GOVERNING_LAW", re.compile(r"\b(governing law|governed by the laws|choice of law)\b", re.I)),
    ("TERMINATION", re.compile(r"\b(termination|terminate this agreement|termination for convenience|termination for cause)\b", re.I)),
    ("ASSIGNMENT", re.compile(r"\b(assignment|assign this agreement|transfer of this agreement)\b", re.I)),
    ("WARRANTIES", re.compile(r"\b(warrant(?:y|ies)|representation and warranty|as is)\b", re.I)),
    ("PAYMENT_TERMS", re.compile(r"\b(payment terms|invoice|net \d+|late fee|fees and expenses|payment of fees)\b", re.I)),
    ("AUDIT_RIGHTS", re.compile(r"\b(audit rights|right to audit|audit records|inspection of records)\b", re.I)),
    ("INSURANCE", re.compile(r"\b(insurance|commercial general liability coverage|cyber liability coverage)\b", re.I)),
    ("DISPUTE_RESOLUTION", re.compile(r"\b(dispute resolution|arbitration|mediation|venue and jurisdiction|exclusive jurisdiction)\b", re.I)),
)


@dataclass(frozen=True)
class SegmentedClause:
    clause_type: str
    title: str
    text: str
    source_page: int | None
    classification_confidence: float


def classify_clause(title: str, text: str) -> tuple[str, float]:
    combined = f"{title}\n{text}"
    for clause_type, pattern in CLAUSE_PATTERNS:
        if pattern.search(combined):
            return clause_type, 0.75  # Heuristic confidence; not a calibrated model score.
    return "OTHER", 0.0


def segment_contract_sections(sections: list[ExtractedSection]) -> list[SegmentedClause]:
    clauses: list[SegmentedClause] = []
    for section in sections:
        heading = section.title if not re.fullmatch(r"(?:Page \d+|Document)", section.title, re.I) else ""
        blocks = _split_page_text(section.text) if not heading else [block for block in re.split(r"\n\s*\n", section.text) if block.strip()]
        for block in blocks:
            text = re.sub(r"\s+", " ", block).strip()
            if not text:
                continue
            title = heading or _guess_title(text)
            clause_type, confidence = classify_clause(title, text)
            clauses.append(
                SegmentedClause(
                    clause_type=clause_type,
                    title=title[:500],
                    text=text,
                    source_page=section.source_page,
                    classification_confidence=confidence,
                )
            )
    return clauses


class ClauseText(Protocol):
    title: str
    text: str


_DURATION_VALUE = r"(?:\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_DURATION_PATTERNS = (
    re.compile(rf"\b(?:initial\s+|original\s+|renewal\s+|contract\s+)?term\s+(?:of|is|shall be|will be|lasts for|shall last for|will last for|shall continue for|will continue for)\s+({_DURATION_VALUE})\s*(years?|months?|days?)\b", re.I),
    re.compile(rf"\bterm\s+of\s+(?:this|the)\s+(?:agreement|contract)\s+(?:is|shall be|will be)\s+({_DURATION_VALUE})\s*(years?|months?|days?)\b", re.I),
    re.compile(rf"\b(?:contract\s+)?(?:duration|period)\s+(?:of|is|shall be)\s+({_DURATION_VALUE})\s*(years?|months?|days?)\b", re.I),
    re.compile(rf"\b({_DURATION_VALUE})\s*[- ]\s*(years?|months?|days?)\s+term\b", re.I),
)


def extract_contract_duration(clauses: list[ClauseText]) -> str | None:
    """Return an explicit term duration when contract text clearly states one."""
    ordered = sorted(
        clauses,
        key=lambda clause: 0 if any(word in clause.title.lower() for word in ("term", "duration")) else 1,
    )
    for clause in ordered:
        source = f"{clause.title}\n{clause.text}"
        for pattern in _DURATION_PATTERNS:
            match = pattern.search(source)
            if match:
                amount = match.group(1).lower()
                unit = match.group(2).lower()
                return f"{amount} {unit}"
    return None


def _split_page_text(text: str) -> list[str]:
    blocks: list[str] = []
    current: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            if current:
                blocks.append("\n".join(current))
                current = []
            continue
        if _is_clause_heading(stripped) and current:
            blocks.append("\n".join(current))
            current = []
        current.append(stripped)
    if current:
        blocks.append("\n".join(current))
    return blocks


def _is_clause_heading(line: str) -> bool:
    if re.match(r"^(?:section\s+)?(?:\d+(?:\.\d+)*|[A-Z])\s*[.)-]\s+\S", line, re.I):
        return True
    words = line.split()
    return 1 < len(words) <= 14 and len(line) <= 120 and line.isupper() and any(character.isalpha() for character in line)


def _guess_title(text: str) -> str:
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "Contract clause")
    numbered = re.match(r"^(?:section\s+)?(?:\d+(?:\.\d+)*|[A-Z])\s*[.)-]?\s+(.+)$", first_line, re.I)
    if numbered:
        return numbered.group(1).strip()[:500]
    sentence = re.split(r"(?<=[.!?])\s+", first_line, maxsplit=1)[0]
    return sentence[:500] or "Contract clause"
