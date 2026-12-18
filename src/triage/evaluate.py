"""Run the pipeline over every labelled claim and measure how well it does.
Results are written to results/eval_<provider>.md so they can be quoted in
the README (and on a CV) with real numbers."""

from __future__ import annotations

import json
import time
from pathlib import Path

from .llm import LLM
from .pipeline import triage_document
from .tools import DATA_DIR, Toolbox

FIELDS = ["claim_id", "policy_id", "claim_type", "incident_date", "report_date", "amount_claimed"]


def _same(field: str, got, expected) -> bool:
    if field == "amount_claimed":
        return abs(float(got) - float(expected)) < 0.01
    return str(got).strip().lower() == str(expected).strip().lower()


def evaluate(llm: LLM, data_dir: Path = DATA_DIR, out_dir: Path = Path("results"),
             audit_dir: Path | str | None = "runs") -> dict:
    labels = json.loads((data_dir / "labels.json").read_text())
    tools = Toolbox()
    rows, field_hits, field_total = [], 0, 0
    route_hits = flag_hits = overrides = 0
    seconds = []

    for claim_file, expected in sorted(labels.items()):
        document = (data_dir / "claims" / claim_file).read_text()
        start = time.perf_counter()
        claim, decision, _ = triage_document(document, llm, tools, audit_dir, Path(claim_file).stem)
        seconds.append(time.perf_counter() - start)

        got = claim.model_dump(mode="json") if claim else {}
        hits = sum(_same(f, got[f], expected["fields"][f]) for f in FIELDS if f in got)
        field_hits += hits
        field_total += len(FIELDS)
        route_ok = decision.route.value == expected["route"]
        flags_ok = sorted(decision.risk_flags) == sorted(expected["flags"])
        route_hits += route_ok
        flag_hits += flags_ok
        overrides += bool(decision.guardrail_overrides)
        rows.append((claim_file, expected["route"], decision.route.value, route_ok,
                     f"{hits}/{len(FIELDS)}", len(decision.guardrail_overrides)))

    n = len(labels)
    summary = {
        "provider": llm.name, "model": llm.model, "claims": n,
        "extraction_field_accuracy": round(field_hits / field_total, 3),
        "route_accuracy": round(route_hits / n, 3),
        "flag_accuracy": round(flag_hits / n, 3),
        "claims_with_guardrail_override": overrides,
        "avg_seconds_per_claim": round(sum(seconds) / n, 2),
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    lines = [f"# Evaluation: {llm.name} ({llm.model})", "",
             "| Metric | Value |", "|---|---|"]
    lines += [f"| {k.replace('_', ' ')} | {v} |" for k, v in summary.items()
              if k not in ("provider", "model")]
    lines += ["", "| Claim | Expected route | Agent route | Correct | Fields correct | Overrides |",
              "|---|---|---|---|---|---|"]
    lines += [f"| {c} | {e} | {g} | {'yes' if ok else 'no'} | {f} | {o} |" for c, e, g, ok, f, o in rows]
    (out_dir / f"eval_{llm.name}.md").write_text("\n".join(lines) + "\n")
    return summary
