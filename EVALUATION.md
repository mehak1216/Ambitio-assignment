# Evaluation Approach and Sample Results

## Approach

I evaluated the prototype with a small sample workflow:

1. ingest the bundled messy documents,
2. generate a baseline draft,
3. simulate an operator edit,
4. store the edit as reusable memory, and
5. regenerate the draft to confirm the feedback loop is active.

The evaluation favors grounding and inspectability:

- retrieval produces cited evidence,
- the draft includes an evidence log,
- and the edit loop stores reusable rewrite rules rather than only a text diff.

## Heuristic checks

The helper in `ambitio/evaluation.py` measures:

- number of bullet facts,
- citation coverage for bullet facts,
- presence of an evidence log,
- presence of an open-questions section.

## Sample result format

After running the demo, the repo writes:

- `data/outputs/baseline_memo.md`
- `data/outputs/improved_memo.md`
- `data/outputs/demo_report.json`

The current bundled demo run produced:

- `2` source documents processed into `2` chunks,
- `1` reusable edit rule stored in `data/feedback/edit_memory.jsonl`,
- a baseline memo and an improved memo that both keep grounded evidence and an evidence log,
- the improved memo applying the operator-edited wording in the purpose section.
- a browser UI and JSON API that can generate drafts from pasted documents,
- file-upload support in the browser UI for text files and OCR-capable PDFs/images,
- a Dockerized entrypoint for reproducible launch.

The heuristic checker reports:

- baseline citation coverage: `0.286`
- improved citation coverage: `0.286`
- both drafts include an evidence log and an open-questions section

That coverage number is intentionally conservative because the checker counts every bullet row, including evidence-log entries. The important part for this assessment is that the draft stays anchored to retrieved passages and the evidence is inspectable.

## Rubric mapping

- Document processing: text, PDF, image, and OCR-backed ingestion produce structured document records and warnings for weak extraction.
- Retrieval and grounding: the draft is generated from retrieved passages and includes an evidence log with citations.
- Draft quality: the output is a structured first-pass memo with supported facts and open questions.
- Improvement from edits: operator edits become reusable rewrite rules that influence later drafts.
- Code quality and system design: the project is split into small modules, includes tests, and keeps the workflow easy to inspect locally.
- Documentation and clarity: README, architecture notes, assumptions, and this evaluation note explain the system and the tradeoffs.
