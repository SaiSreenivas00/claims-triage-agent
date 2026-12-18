"""Command line entry point.

    triage run data/claims/CLM-1001.txt          # triage one claim
    triage eval                                  # score every labelled claim
    triage run CLAIM --provider openai --model <model-name>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .evaluate import evaluate
from .llm import get_llm
from .pipeline import triage_document


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="triage", description="Insurance claims triage agent")
    parser.add_argument("--provider", help="mock, openai, anthropic or ollama (default: $TRIAGE_PROVIDER or mock)")
    parser.add_argument("--model", help="model name (default: $TRIAGE_MODEL)")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="triage one claim document")
    run.add_argument("path", type=Path)
    sub.add_parser("eval", help="evaluate against the labelled sample claims")
    args = parser.parse_args(argv)

    llm = get_llm(args.provider, args.model)
    if args.command == "run":
        claim, decision, audit = triage_document(args.path.read_text(), llm, label=args.path.stem)
        print(json.dumps(decision.model_dump(mode="json"), indent=2))
        print(f"\nAudit trail: {audit.path}")
    else:
        print(json.dumps(evaluate(llm), indent=2))
        print(f"\nReport written to results/eval_{llm.name}.md")


if __name__ == "__main__":
    main()
