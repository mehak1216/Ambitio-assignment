from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Dict, List, Tuple

from .draft import generate_grounded_memo
from .extract import load_document, load_document_from_bytes, load_document_from_text, save_document_record
from .feedback import EditMemory
from .models import DraftArtifact, DocumentRecord
from .retrieval import RetrievalIndex, build_index, build_query_from_documents, retrieve


def ingest_documents(input_dir: Path, output_dir: Path) -> Dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    records: List[DocumentRecord] = []
    for path in sorted(input_dir.iterdir()):
        if path.is_dir():
            continue
        if path.suffix.lower() not in {".txt", ".md", ".rst", ".json", ".yaml", ".yml", ".pdf"}:
            continue
        record = load_document(path)
        records.append(record)
        save_document_record(record, output_dir / f"{path.stem}.json")
    index_payload = build_index_payload(records)
    (output_dir / "index.json").write_text(json.dumps(index_payload, indent=2), encoding="utf-8")
    return index_payload


def build_index_payload(records: List[DocumentRecord]) -> Dict[str, object]:
    all_chunks = [chunk for record in records for chunk in record.chunks]
    index = build_index(all_chunks)
    return {
        "documents": [record.to_dict() for record in records],
        "chunks": [chunk.to_dict() for chunk in all_chunks],
        "avg_chunk_len": index.avg_chunk_len,
        "document_frequency": index.document_frequency,
    }


def ingest_text_documents(documents: List[Dict[str, str]]) -> Dict[str, object]:
    records = []
    for position, document in enumerate(documents, start=1):
        document_id = document.get("document_id") or document.get("name") or f"doc_{position}"
        source_path = document.get("source_path", "<memory>")
        file_type = document.get("file_type", "txt")
        if "content_base64" in document and document["content_base64"]:
            raw_bytes = base64.b64decode(document["content_base64"])
            record = load_document_from_bytes(
                document_id=document_id,
                raw_bytes=raw_bytes,
                source_path=source_path,
                file_type=file_type,
            )
        else:
            raw_text = document.get("text", "")
            record = load_document_from_text(
                document_id=document_id,
                raw_text=raw_text,
                source_path=source_path,
                file_type=file_type,
            )
        records.append(record)
    return build_index_payload(records)


def load_index(index_path: Path) -> RetrievalIndex:
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    return load_index_payload(payload)


def load_index_payload(payload: Dict[str, object]) -> RetrievalIndex:
    from .models import Chunk

    chunks = [Chunk(**item) for item in payload.get("chunks", [])]
    return build_index(chunks)


def draft_from_payload(payload: Dict[str, object], task: str, memory_path: Path | None = None, top_k: int = 5) -> DraftArtifact:
    from .models import Chunk

    chunks = [Chunk(**item) for item in payload.get("chunks", [])]
    docs = [doc for doc in payload.get("documents", [])]
    index = build_index(chunks)
    query_terms = build_query_from_documents([doc.get("structured", {}) for doc in docs])
    retrieved = retrieve(task, index, top_k=top_k, extra_terms=query_terms)
    title = "Grounded internal memo"
    documents_summary = {
        "title": title,
        "warnings": [warning for doc in docs for warning in doc.get("warnings", [])],
        "documents": docs,
    }
    memory = EditMemory(memory_path) if memory_path else None
    learned_rules = memory.applicable_rules(task) if memory else []
    return generate_grounded_memo(
        task=task,
        source_title=title or "",
        documents_summary=documents_summary,
        retrieved=retrieved,
        learned_rules=learned_rules,
    )


def draft_from_records(records: List[DocumentRecord], task: str, memory_path: Path | None = None, top_k: int = 5) -> DraftArtifact:
    return draft_from_payload(build_index_payload(records), task=task, memory_path=memory_path, top_k=top_k)


def run_draft(index_path: Path, task: str, memory_path: Path | None = None, top_k: int = 5) -> DraftArtifact:
    payload = json.loads(index_path.read_text(encoding="utf-8"))
    return draft_from_payload(payload, task=task, memory_path=memory_path, top_k=top_k)


def record_operator_edit(memory_path: Path, task: str, original: str, edited: str) -> Dict[str, object]:
    memory = EditMemory(memory_path)
    rules = memory.add_edit(task=task, original=original, edited=edited)
    memory.save()
    return {"stored_rules": [rule.to_dict() for rule in rules], "rule_count": len(memory.rules)}


def run_demo(base_dir: Path | None = None) -> Dict[str, object]:
    base_dir = base_dir or Path.cwd()
    sample_input = base_dir / "data" / "sample_docs"
    sample_output = base_dir / "data" / "processed"
    memory_path = base_dir / "data" / "feedback" / "edit_memory.jsonl"
    sample_output.mkdir(parents=True, exist_ok=True)
    memory_path.parent.mkdir(parents=True, exist_ok=True)
    if memory_path.exists():
        memory_path.unlink()

    index_payload = ingest_documents(sample_input, sample_output)
    index_path = sample_output / "index.json"
    task = "Prepare a grounded internal memo summarizing the notice, payment status, and any uncertainty."
    baseline = run_draft(index_path=index_path, task=task, memory_path=memory_path)
    baseline_path = base_dir / "data" / "outputs" / "baseline_memo.md"
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    baseline_path.write_text(baseline.markdown, encoding="utf-8")

    edited = simulate_operator_edit(baseline.markdown)
    edit_report = record_operator_edit(memory_path, task, baseline.markdown, edited)

    improved = run_draft(index_path=index_path, task=task, memory_path=memory_path)
    improved_path = base_dir / "data" / "outputs" / "improved_memo.md"
    improved_path.write_text(improved.markdown, encoding="utf-8")

    report = {
        "processed_documents": len(index_payload.get("documents", [])),
        "processed_chunks": len(index_payload.get("chunks", [])),
        "baseline_output": str(baseline_path),
        "improved_output": str(improved_path),
        "memory_path": str(memory_path),
        "stored_rules": edit_report["stored_rules"],
        "rule_count": edit_report["rule_count"],
    }
    (base_dir / "data" / "outputs" / "demo_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def simulate_operator_edit(markdown: str) -> str:
    edited = markdown.replace(
        "This memo is a first-pass, evidence-backed summary generated from the supplied documents and retrieved passages.",
        "This memo is a first-pass, evidence-backed summary grounded in the supplied documents and retrieved passages.",
    )
    return edited
