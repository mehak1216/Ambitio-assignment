from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Sequence, Tuple

from .models import Chunk, RetrievedChunk


TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9/_'-]*")


@dataclass
class RetrievalIndex:
    chunks: List[Chunk]
    document_frequency: Dict[str, int]
    avg_chunk_len: float


def tokenize(text: str) -> List[str]:
    return [token.lower() for token in TOKEN_RE.findall(text)]


def build_index(chunks: Sequence[Chunk]) -> RetrievalIndex:
    document_frequency: Dict[str, int] = defaultdict(int)
    total_len = 0
    for chunk in chunks:
        tokens = set(tokenize(chunk.text))
        total_len += len(tokenize(chunk.text))
        for token in tokens:
            document_frequency[token] += 1
    avg_chunk_len = total_len / max(len(chunks), 1)
    return RetrievalIndex(chunks=list(chunks), document_frequency=dict(document_frequency), avg_chunk_len=avg_chunk_len)


def score_chunk(query_tokens: Sequence[str], chunk: Chunk, index: RetrievalIndex, k1: float = 1.5, b: float = 0.75) -> Tuple[float, List[str]]:
    tokens = tokenize(chunk.text)
    if not tokens or not query_tokens:
        return 0.0, []
    freqs = Counter(tokens)
    score = 0.0
    matched_terms: List[str] = []
    q_unique = list(dict.fromkeys(query_tokens))
    for token in q_unique:
        tf = freqs.get(token, 0)
        if not tf:
            continue
        df = index.document_frequency.get(token, 0)
        idf = math.log(1 + (len(index.chunks) - df + 0.5) / (df + 0.5))
        denom = tf + k1 * (1 - b + b * len(tokens) / max(index.avg_chunk_len, 1.0))
        score += idf * ((tf * (k1 + 1)) / denom)
        matched_terms.append(token)
    phrase_boost = 0.0
    query_text = " ".join(q_unique)
    chunk_text = chunk.text.lower()
    for phrase in [query_text] + [" ".join(q_unique[i : i + 2]) for i in range(max(len(q_unique) - 1, 0))]:
        if phrase and phrase in chunk_text:
            phrase_boost += 0.4
    return score + phrase_boost, matched_terms


def retrieve(query: str, index: RetrievalIndex, top_k: int = 5, extra_terms: Sequence[str] | None = None) -> List[RetrievedChunk]:
    terms = tokenize(query)
    if extra_terms:
        terms.extend(token.lower() for token in extra_terms if token)
    ranked: List[RetrievedChunk] = []
    for chunk in index.chunks:
        score, matched_terms = score_chunk(terms, chunk, index)
        if score > 0:
            ranked.append(RetrievedChunk(score=score, chunk=chunk, matched_terms=matched_terms))
    ranked.sort(key=lambda item: (item.score, len(item.matched_terms)), reverse=True)
    return ranked[:top_k]


def build_query_from_documents(structured_docs: Sequence[Dict[str, object]]) -> List[str]:
    terms: List[str] = []
    for structured in structured_docs:
        title = structured.get("title")
        if isinstance(title, str):
            terms.extend(tokenize(title))
        for date in structured.get("dates", []) or []:
            terms.extend(tokenize(str(date)))
        for pair in structured.get("key_value_pairs", []) or []:
            if isinstance(pair, dict):
                terms.extend(tokenize(str(pair.get("field", ""))))
                terms.extend(tokenize(str(pair.get("value", ""))))
    return terms

