"""The two LLM steps: extracting fields from a document, and the tool-calling
triage loop.

The agent speaks a simple JSON protocol rather than a vendor's native
function-calling API, so the same loop works with every provider. Each reply
is parsed and validated; mistakes are fed back to the model to fix, with a
hard limit on steps so a confused model cannot loop forever."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from .audit import AuditLog
from .llm import LLM
from .prompts import AGENT_SYSTEM, EXTRACTION_SYSTEM
from .schemas import ClaimExtract, TriageDecision
from .tools import Toolbox

MAX_AGENT_STEPS = 8
MAX_EXTRACTION_ATTEMPTS = 2
REQUIRED_TOOLS = {"check_coverage", "fraud_signals"}


class AgentError(RuntimeError):
    pass


def parse_json(text: str) -> dict[str, Any]:
    """Pull one JSON object out of a model reply, allowing for ```json fences
    or a sentence before it."""
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    candidate = fenced.group(1) if fenced else text[text.find("{"): text.rfind("}") + 1]
    if not candidate:
        raise ValueError("no JSON object found")
    obj = json.loads(candidate)
    if not isinstance(obj, dict):
        raise ValueError("expected a JSON object")
    return obj


def extract_claim(llm: LLM, document: str, audit: AuditLog) -> ClaimExtract:
    messages = [{"role": "user", "content": document}]
    for attempt in range(1, MAX_EXTRACTION_ATTEMPTS + 1):
        raw = llm.complete(EXTRACTION_SYSTEM, messages)
        audit.log("extraction_reply", attempt=attempt, raw=raw)
        try:
            claim = ClaimExtract.model_validate(parse_json(raw))
            audit.log("extraction_ok", claim=claim.model_dump(mode="json"))
            return claim
        except (ValueError, ValidationError) as exc:
            audit.log("extraction_invalid", attempt=attempt, error=str(exc))
            messages += [
                {"role": "assistant", "content": raw},
                {"role": "user", "content": f"That was not valid: {exc}. Reply with the JSON object only."},
            ]
    raise AgentError("could not extract valid claim fields from the document")


def run_agent(llm: LLM, claim: ClaimExtract, tools: Toolbox, audit: AuditLog) -> TriageDecision:
    messages = [{"role": "user", "content": "CLAIM:\n" + claim.model_dump_json(indent=2)}]
    called: set[str] = set()

    def feedback(text: str) -> None:
        messages.append({"role": "user", "content": text})

    for step in range(1, MAX_AGENT_STEPS + 1):
        raw = llm.complete(AGENT_SYSTEM, messages)
        messages.append({"role": "assistant", "content": raw})
        try:
            reply = parse_json(raw)
        except ValueError as exc:
            audit.log("agent_invalid_json", step=step, raw=raw, error=str(exc))
            feedback(f"ERROR: reply was not valid JSON ({exc}). Reply with one JSON object only.")
            continue

        if "final" in reply:
            missing = REQUIRED_TOOLS - called
            if missing:
                audit.log("agent_finished_early", step=step, missing=sorted(missing))
                feedback(f"ERROR: call {sorted(missing)} before giving a final answer.")
                continue
            try:
                decision = TriageDecision.model_validate({**reply["final"], "claim_id": claim.claim_id})
            except (ValidationError, TypeError) as exc:
                audit.log("agent_invalid_final", step=step, raw=raw, error=str(exc))
                feedback(f"ERROR: final answer was invalid: {exc}. Fix it and reply again.")
                continue
            audit.log("agent_final", step=step, decision=decision.model_dump(mode="json"))
            return decision

        tool, args = reply.get("tool"), reply.get("args") or {}
        result = tools.call(str(tool), args if isinstance(args, dict) else {})
        if "error" not in result:
            called.add(str(tool))
        audit.log("tool_call", step=step, thought=reply.get("thought"), tool=tool, args=args, result=result)
        feedback(f"TOOL_RESULT {tool}:\n{json.dumps(result, default=str)}")

    raise AgentError(f"agent did not reach a decision within {MAX_AGENT_STEPS} steps")
