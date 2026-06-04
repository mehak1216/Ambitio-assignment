from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict
from typing import Dict, List, Sequence, Tuple

from .feedback import apply_rules
from .models import DraftArtifact, RetrievedChunk
from .retrieval import tokenize


SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def generate_grounded_memo(
    task: str,
    source_title: str,
    documents_summary: Dict[str, object],
    retrieved: Sequence[RetrievedChunk],
    learned_rules: Sequence[object] | None = None,
) -> DraftArtifact:
    learned_rules = learned_rules or []
    evidence_bullets = build_evidence_bullets(retrieved)
    missing = build_open_questions(documents_summary, retrieved)
    title = source_title or "Grounded internal memo"
    query_terms = tokenize(task)
    if not query_terms:
        query_terms = tokenize(source_title or "")

    lines: List[str] = []
    lines.append(f"# {title}")
    lines.append("")
    lines.append("## Purpose")
    lines.append(
        "This memo is a first-pass, evidence-backed summary generated from the supplied documents and retrieved passages."
    )
    lines.append("")
    lines.append("## Supported facts")
    if evidence_bullets:
        lines.extend(f"- {bullet}" for bullet in evidence_bullets)
    else:
        lines.append("- No sufficiently relevant passage was retrieved for this task.")
    lines.append("")
    lines.append("## Open questions")
    if missing:
        lines.extend(f"- {item}" for item in missing)
    else:
        lines.append("- The available documents do not flag any obvious unresolved items.")
    lines.append("")
    lines.append("## Evidence log")
    if retrieved:
        for item in retrieved:
            excerpt = excerpt_from_chunk(item.chunk.text, query_terms)
            lines.append(
                f"- `{item.chunk.document_id}/{item.chunk.chunk_id}` score={item.score:.2f} "
                f"terms={', '.join(item.matched_terms[:6]) or 'n/a'}"
            )
            lines.append(f"  - {excerpt}")
    else:
        lines.append("- No evidence available.")
    markdown = "\n".join(lines).strip() + "\n"
    markdown = apply_rules(markdown, learned_rules)
    return DraftArtifact(title=title, markdown=markdown, evidence=list(retrieved), structured_summary=documents_summary)


def build_evidence_bullets(retrieved: Sequence[RetrievedChunk]) -> List[str]:
    bullets: List[str] = []
    used_sentences: set[str] = set()
    for item in retrieved:
        sentence = excerpt_from_chunk(item.chunk.text, item.matched_terms or tokenize(item.chunk.text))
        if not sentence:
            continue
        citation = f"[{item.chunk.document_id}:{item.chunk.chunk_id}]"
        bullet = f"{sentence} {citation}"
        if bullet not in used_sentences:
            used_sentences.add(bullet)
            bullets.append(bullet)
    return bullets


def excerpt_from_chunk(text: str, query_terms: Sequence[str], max_len: int = 220) -> str:
    candidates = []
    for raw_line in text.splitlines():
        line = raw_line.strip(" -*\t")
        if not line:
            continue
        if len(line) < 8:
            continue
        if line.isupper() and len(line.split()) <= 6:
            continue
        if line.endswith(":") and line.count(" ") < 4:
            continue
        candidates.extend(s.strip() for s in SENTENCE_SPLIT_RE.split(line) if s.strip())
    if not candidates:
        candidates = [s.strip() for s in SENTENCE_SPLIT_RE.split(text) if s.strip()]
    if not candidates:
        return truncate(text, max_len)
    query_terms = [term.lower() for term in query_terms if term]
    best = candidates[0]
    best_score = -1
    for sentence in candidates:
        score = sum(1 for term in query_terms if term in sentence.lower())
        if re.search(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", sentence):
            score += 1
        if re.search(r"\b\d{1,3}(?:,\d{3})+(?:\.\d+)?\b", sentence):
            score += 2
        if re.search(r"\b(?:pay|paid|rent|notice|demand|follow-up|unclear|uncertainty|promise)\b", sentence, re.I):
            score += 1
        if re.search(r"\b(?:amount|outstanding|balance|due|invoice|fees?)\b", sentence, re.I):
            score += 2
        if score > best_score:
            best_score = score
            best = sentence
    return truncate(best, max_len)


def truncate(text: str, max_len: int) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def build_open_questions(documents_summary: Dict[str, object], retrieved: Sequence[RetrievedChunk]) -> List[str]:
    notes: List[str] = []
    warnings = documents_summary.get("warnings") or []
    if isinstance(warnings, list):
        notes.extend(str(item) for item in warnings)
    if not retrieved:
        notes.append("The query did not retrieve a strongly matching passage, so the draft should be treated as provisional.")
    return notes
