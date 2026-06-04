# Architecture Overview

## Goal

The system turns noisy source documents into a grounded draft that can be inspected and improved by an operator.

## Pipeline

1. **Ingestion**
   - Reads `.txt`, `.md`, `.json`, and `.pdf` files.
   - Normalizes text, preserves paragraph boundaries, and records warnings when extraction looks weak.
   - Extracts simple structured fields such as title, dates, and key-value pairs.

2. **Chunking**
   - Breaks each document into overlapping chunks.
   - Each chunk keeps a document id and chunk id for later citation.

3. **Retrieval**
   - Builds a lightweight BM25-style index over chunks.
   - Accepts a drafting task plus optional document-derived query terms.
   - Returns top passages with scores and matched terms.

4. **Draft generation**
   - Generates a fixed-format internal memo.
   - Every factual bullet is grounded in retrieved evidence.
   - Includes an evidence log so reviewers can inspect provenance.

5. **Improvement loop**
   - Stores operator edits as sentence-level rewrite rules.
   - Reuses those rules when the same or a similar task appears again.
   - This is intentionally lightweight heuristic memory, not a trained model.

6. **Serving layer**
   - A stdlib HTTP server exposes the workflow as JSON endpoints.
   - A small browser UI makes it easy to paste documents, upload files, generate a draft, and inspect the result.
   - Docker wraps the same entrypoint for reproducible launch.

## Why this design

- It is small enough to understand quickly.
- It keeps retrieval and generation separate, which makes grounding easier to inspect.
- The edit memory is simple JSONL, which is easy to review and extend.
- The PDF/OCR layer is pragmatic and depends on locally installed OCR tooling for scanned or image-based files.
- The serving layer avoids third-party web frameworks so the prototype stays runnable in a bare Python environment.
