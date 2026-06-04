from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Chunk:
    document_id: str
    chunk_id: str
    text: str
    page: Optional[int] = None
    section: Optional[str] = None
    confidence: float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "document_id": self.document_id,
            "chunk_id": self.chunk_id,
            "text": self.text,
            "page": self.page,
            "section": self.section,
            "confidence": self.confidence,
        }


@dataclass
class DocumentRecord:
    document_id: str
    source_path: str
    file_type: str
    raw_text: str
    normalized_text: str
    structured: Dict[str, Any] = field(default_factory=dict)
    chunks: List[Chunk] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "document_id": self.document_id,
            "source_path": self.source_path,
            "file_type": self.file_type,
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "structured": self.structured,
            "chunks": [chunk.to_dict() for chunk in self.chunks],
            "warnings": self.warnings,
        }


@dataclass
class RetrievedChunk:
    score: float
    chunk: Chunk
    matched_terms: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "score": self.score,
            "matched_terms": self.matched_terms,
            "chunk": self.chunk.to_dict(),
        }


@dataclass
class DraftArtifact:
    title: str
    markdown: str
    evidence: List[RetrievedChunk]
    structured_summary: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "markdown": self.markdown,
            "structured_summary": self.structured_summary,
            "evidence": [item.to_dict() for item in self.evidence],
        }


@dataclass
class EditRule:
    source: str
    target: str
    task_terms: List[str] = field(default_factory=list)
    confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "task_terms": self.task_terms,
            "confidence": self.confidence,
        }

