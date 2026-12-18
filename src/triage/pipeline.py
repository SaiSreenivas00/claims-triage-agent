"""End-to-end triage for one document: redact -> extract -> agent -> guardrails.
If any LLM step fails, the claim falls back to a human instead of failing
silently."""

from __future__ import annotations

from pathlib import Path

from .agent import AgentError, extract_claim, run_agent
from .audit import AuditLog
from .guardrails import apply_guardrails
from .llm import LLM
from .prompts import PROMPT_VERSION
from .redact import redact
from .schemas import ClaimExtract, Route, TriageDecision
from .tools import Toolbox


def triage_document(
    document: str, llm: LLM, tools: Toolbox | None = None,
    audit_dir: Path | str | None = "runs", label: str = "claim",
) -> tuple[ClaimExtract | None, TriageDecision, AuditLog]:
    tools = tools or Toolbox()
    audit = AuditLog(audit_dir, label, provider=llm.name, model=llm.model, prompt_version=PROMPT_VERSION)

    clean, removed = redact(document)
    audit.log("redacted", removed=removed)

    try:
        claim = extract_claim(llm, clean, audit)
    except AgentError as exc:
        decision = TriageDecision(
            claim_id=label, route=Route.STANDARD_REVIEW, reasons=[str(exc)],
            summary="Automatic extraction failed, so this claim needs a person to read it.",
        )
        audit.log("fallback", reason=str(exc), decision=decision.model_dump(mode="json"))
        return None, decision, audit

    try:
        proposed = run_agent(llm, claim, tools, audit)
    except AgentError as exc:
        proposed = TriageDecision(
            claim_id=claim.claim_id, route=Route.STANDARD_REVIEW, reasons=[str(exc)],
            summary="The agent did not finish, so this claim needs a person to review it.",
        )
        audit.log("fallback", reason=str(exc))

    decision = apply_guardrails(proposed, claim, tools)
    audit.log("decision", decision=decision.model_dump(mode="json"))
    return claim, decision, audit
