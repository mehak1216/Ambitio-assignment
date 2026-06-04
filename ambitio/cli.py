from __future__ import annotations

import argparse
import json
from pathlib import Path

from .pipeline import ingest_documents, record_operator_edit, run_demo, run_draft
from .server import serve


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambitio", description="Ambitio assessment prototype")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest = sub.add_parser("ingest", help="Process a directory of documents into an index")
    ingest.add_argument("input_dir", type=Path)
    ingest.add_argument("output_dir", type=Path)

    draft = sub.add_parser("draft", help="Generate a grounded memo from a processed index")
    draft.add_argument("index_path", type=Path)
    draft.add_argument("--task", required=True)
    draft.add_argument("--memory", type=Path, default=None)
    draft.add_argument("--output", type=Path, default=None)
    draft.add_argument("--top-k", type=int, default=5)

    learn = sub.add_parser("learn", help="Store an operator edit as reusable feedback")
    learn.add_argument("--memory", type=Path, required=True)
    learn.add_argument("--task", required=True)
    learn.add_argument("--original", type=Path, required=True)
    learn.add_argument("--edited", type=Path, required=True)

    demo = sub.add_parser("demo", help="Run the full sample workflow")
    demo.add_argument("--base-dir", type=Path, default=Path.cwd())

    serve_cmd = sub.add_parser("serve", help="Run the local HTTP app")
    serve_cmd.add_argument("--host", default="127.0.0.1")
    serve_cmd.add_argument("--port", type=int, default=8000)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if args.command == "ingest":
        report = ingest_documents(args.input_dir, args.output_dir)
        print(json.dumps(report, indent=2))
        return
    if args.command == "draft":
        draft = run_draft(args.index_path, task=args.task, memory_path=args.memory, top_k=args.top_k)
        if args.output:
            args.output.write_text(draft.markdown, encoding="utf-8")
        print(draft.markdown)
        return
    if args.command == "learn":
        payload = record_operator_edit(
            args.memory,
            task=args.task,
            original=args.original.read_text(encoding="utf-8"),
            edited=args.edited.read_text(encoding="utf-8"),
        )
        print(json.dumps(payload, indent=2))
        return
    if args.command == "demo":
        report = run_demo(args.base_dir)
        print(json.dumps(report, indent=2))
        return
    if args.command == "serve":
        serve(host=args.host, port=args.port)
        return


if __name__ == "__main__":
    main()
