# Ambitio Assessment Submission

This repository contains a submission-ready prototype for the Ambitio AI Intern assessment.

## Reviewer quick path

If you are reviewing this submission under time pressure, the fastest path is:

1. Run `python -m ambitio demo`
2. Open `http://127.0.0.1:8000`
3. Open [`/docs`](http://127.0.0.1:8000/docs) for the API and workflow reference
4. Inspect `data/outputs/baseline_memo.md`, `data/outputs/improved_memo.md`, and `data/outputs/demo_report.json`
5. Run `python -m unittest`

## Executive summary

This submission demonstrates a grounded document-understanding pipeline for messy legal-style inputs. It extracts usable text, retrieves supporting passages, generates an evidence-backed draft, and learns from operator edits through reusable rewrite rules.

## What it does

- ingests messy legal-style documents from text, PDF, image, and OCR-backed inputs,
- extracts usable text plus simple structured fields,
- retrieves evidence relevant to a drafting task,
- generates a grounded first-pass internal memo, and
- stores operator edits as reusable rewrite rules that improve later drafts.
- exposes the same workflow through a local HTTP app,
- includes a browser-based UI for review, and
- ships with Docker for reproducible launch.

## Project layout

- `ambitio/` core pipeline code
- `data/sample_docs/` sample source documents and an example edited draft
- `data/sample_edits/` an example edited draft that is not ingested as source material
- `data/processed/` generated extraction artifacts and the retrieval index
- `data/outputs/` generated memo samples and the demo report
- `web/` browser UI and docs served by the local HTTP app
- `tests/` lightweight regression tests

## How to run

The prototype uses only the Python standard library.

### Run the demo workflow

```bash
python -m ambitio demo
```

This will:

1. ingest the sample documents,
2. build a retrieval index,
3. generate a baseline memo,
4. simulate an operator edit,
5. store reusable feedback rules, and
6. generate an improved memo.

### Generate a draft from your own documents

```bash
python -m ambitio ingest path/to/docs path/to/processed
python -m ambitio draft path/to/processed/index.json --task "Summarize the notice and payment status." --output draft.md
```

### Learn from an operator edit

```bash
python -m ambitio learn --memory path/to/edit_memory.jsonl --task "Summarize the notice and payment status." --original draft.md --edited edited.md
```

### Run the local web app

```bash
python -m ambitio serve
```

Open `http://127.0.0.1:8000` in a browser.

The web app accepts pasted text documents and file uploads. For scanned PDFs and images, it uses locally available OCR support, falling back from Python OCR libraries to a local `tesseract` binary when present.

### Run with Docker

```bash
docker compose up --build
```

## Architecture overview

See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the pipeline design and grounding strategy.

## Assumptions and tradeoffs

See [`ASSUMPTIONS.md`](ASSUMPTIONS.md) for scope decisions and design tradeoffs.

## Evaluation

See [`EVALUATION.md`](EVALUATION.md) for the evaluation approach and the sample results produced by the demo workflow.

## Reviewer value

- It addresses the assignment requirements end to end: document processing, grounded retrieval, draft generation, and improvement from operator edits.
- It gives reviewers concrete artifacts to inspect: outputs, evidence logs, demo files, and tests.
- It stays easy to run locally, which reduces review friction.

## Tests

```bash
python -m unittest
```

## API endpoints

- `GET /api/health`
- `POST /api/ingest`
- `POST /api/draft`
- `POST /api/learn`
- `POST /api/demo`

Example:

Send this JSON body to `POST /api/draft` with `curl`, Postman, or the browser console:

```json
{
  "task": "Summarize the notice and payment status.",
  "documents": [
    {
      "document_id": "doc1",
      "name": "doc1",
      "text": "NOTICE\n\nThe tenant has failed to pay rent. Outstanding amount noted in the file: 72,000 INR.",
      "source_path": "<ui:1>"
    }
  ]
}
```
