from __future__ import annotations

import json
import re
from dataclasses import asdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

from .models import EditRule
from .retrieval import tokenize


SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n{2,}")


class EditMemory:
    def __init__(self, path: Path):
        self.path = path
        self.rules: List[EditRule] = []
        if path.exists():
            self._load()

    def _load(self) -> None:
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            payload = json.loads(line)
            self.rules.append(EditRule(**payload))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8") as handle:
            for rule in self.rules:
                handle.write(json.dumps(rule.to_dict(), ensure_ascii=False) + "\n")

    def add_edit(self, task: str, original: str, edited: str) -> List[EditRule]:
        task_terms = tokenize(task)
        original_sentences = [s.strip() for s in SENTENCE_RE.split(original) if s.strip()]
        edited_sentences = [s.strip() for s in SENTENCE_RE.split(edited) if s.strip()]
        extracted: List[EditRule] = []
        for src, tgt in pair_sentences(original_sentences, edited_sentences):
            if not src or not tgt or src == tgt:
                continue
            ratio = SequenceMatcher(None, src.lower(), tgt.lower()).ratio()
            if ratio < 0.35:
                continue
            rule = EditRule(source=src, target=tgt, task_terms=task_terms, confidence=ratio)
            extracted.append(rule)
            self.rules.append(rule)
        return extracted

    def applicable_rules(self, task: str, limit: int = 8) -> List[EditRule]:
        task_tokens = set(tokenize(task))
        scored = []
        for rule in self.rules:
            overlap = len(task_tokens.intersection(rule.task_terms))
            if overlap == 0:
                continue
            scored.append((overlap + rule.confidence, rule))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [rule for _, rule in scored[:limit]]


def pair_sentences(original: Sequence[str], edited: Sequence[str]) -> List[tuple[str, str]]:
    matcher = SequenceMatcher(None, original, edited)
    pairs: List[tuple[str, str]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        src = " ".join(original[i1:i2]).strip()
        tgt = " ".join(edited[j1:j2]).strip()
        if src or tgt:
            pairs.append((src, tgt))
    return pairs


def apply_rules(text: str, rules: Sequence[EditRule]) -> str:
    updated = text
    ordered_rules = sorted(rules, key=lambda rule: len(rule.source), reverse=True)
    for rule in ordered_rules:
        if rule.source and rule.source in updated:
            updated = updated.replace(rule.source, rule.target)
            continue
        updated = _replace_near_matches(updated, rule.source, rule.target)
    return updated


def _replace_near_matches(text: str, source: str, target: str) -> str:
    if not source:
        return text
    sentences = [s.strip() for s in SENTENCE_RE.split(text) if s.strip()]
    rebuilt: List[str] = []
    for sentence in sentences:
        ratio = SequenceMatcher(None, sentence.lower(), source.lower()).ratio()
        if ratio >= 0.83:
            rebuilt.append(target)
        else:
            rebuilt.append(sentence)
    if rebuilt:
        return "\n\n".join(rebuilt)
    return text

