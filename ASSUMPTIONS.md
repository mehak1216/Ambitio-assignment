# Assumptions and Tradeoffs

## Assumptions

- The reviewer wants a practical prototype rather than production-grade legal automation.
- A first-pass internal memo is an acceptable draft type.
- Sample documents may be synthetic.
- PDF support can be best-effort in this submission, with the pipeline structured so a stronger OCR backend can be added later.
- A small stdlib HTTP server is enough for the optional API/UI requirement.

## Tradeoffs

- I prioritized a transparent retrieval-and-citation flow over a more complex generative model.
- I used standard-library code so the project is easy to run in a fresh environment.
- The edit-learning loop is heuristic by design: it captures reusable rewrite patterns without depending on a separate ML training stack.
- Scanned and handwritten PDFs can be processed only when compatible OCR tools are installed locally.
- The PDF extractor is intentionally lightweight and may not handle every scanned file layout.

## What is not implemented

- No external LLM API call.
- No database.
- No full OCR dependency chain in the default environment.
- No third-party web framework dependency.
