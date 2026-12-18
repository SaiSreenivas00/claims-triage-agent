import json

import pytest

from triage.agent import AgentError, parse_json, run_agent
from triage.audit import AuditLog
from triage.guardrails import apply_guardrails
from triage.mock_llm import MockLLM
from triage.pipeline import triage_document
from triage.schemas import ClaimExtract, Route, TriageDecision
from triage.tools import DATA_DIR, Toolbox

LABELS = json.loads((DATA_DIR / "labels.json").read_text())
FORM_CLAIMS = [f for f in LABELS if (DATA_DIR / "claims" / f).read_text().startswith("CLAIM NOTIFICATION")]


class ScriptedLLM:
    """Replays fixed replies, to test how the agent copes with bad model output."""

    name, model = "scripted", "scripted"

    def __init__(self, replies):
        self.replies = list(replies)

    def complete(self, system, messages):
        return self.replies.pop(0)


def make_claim(**overrides):
    base = dict(claim_id="CLM-1001", policy_id="POL-2001", claimant_name="Amelia Hart", claim_type="home",
                incident_date="2026-03-14", report_date="2026-03-16", amount_claimed=2450,
                description="Water damage")
    return ClaimExtract.model_validate({**base, **overrides})


def test_parse_json_handles_code_fences_and_chatter():
    assert parse_json('Sure!\n```json\n{"tool": "get_policy"}\n```') == {"tool": "get_policy"}
    assert parse_json('Here you go: {"final": {}}') == {"final": {}}
    with pytest.raises(ValueError):
        parse_json("no json here")


@pytest.mark.parametrize("claim_file", FORM_CLAIMS)
def test_mock_pipeline_routes_form_claims_correctly(claim_file):
    document = (DATA_DIR / "claims" / claim_file).read_text()
    claim, decision, _ = triage_document(document, MockLLM(), audit_dir=None, label=claim_file)
    assert decision.route.value == LABELS[claim_file]["route"]
    assert sorted(decision.risk_flags) == LABELS[claim_file]["flags"]


def test_unreadable_document_falls_back_to_human_review():
    claim, decision, audit = triage_document("Just a note, nothing structured.", MockLLM(), audit_dir=None)
    assert claim is None
    assert decision.route == Route.STANDARD_REVIEW and decision.needs_human_review
    assert any(e["event"] == "fallback" for e in audit.events)


def test_agent_recovers_from_invalid_json_and_early_finish():
    final = json.dumps({"final": {"route": "FAST_TRACK", "covered": True, "reasons": ["ok"],
                                  "summary": "Fine."}})
    llm = ScriptedLLM([
        "not json at all",
        final,  # tries to finish before calling the required tools
        json.dumps({"tool": "check_coverage", "args": {"policy_id": "POL-2001", "claim_type": "home",
                                                        "incident_date": "2026-03-14", "amount": 2450}}),
        json.dumps({"tool": "fraud_signals", "args": {"policy_id": "POL-2001", "incident_date": "2026-03-14",
                                                       "report_date": "2026-03-16", "amount": 2450}}),
        final,
    ])
    audit = AuditLog(None, "test")
    decision = run_agent(llm, make_claim(), Toolbox(), audit)
    events = [e["event"] for e in audit.events]
    assert decision.route == Route.FAST_TRACK
    assert "agent_invalid_json" in events and "agent_finished_early" in events


def test_agent_gives_up_after_max_steps():
    llm = ScriptedLLM(["{}"] * 20)
    with pytest.raises(AgentError):
        run_agent(llm, make_claim(), Toolbox(), AuditLog(None, "test"))


def test_guardrails_override_a_wrong_fast_track():
    claim = make_claim(claim_id="CLM-1004", policy_id="POL-2004", incident_date="2026-03-05",
                       report_date="2026-03-06", amount_claimed=18500)
    wrong = TriageDecision(claim_id="CLM-1004", route=Route.FAST_TRACK, reasons=["looks fine"],
                           summary="Pay it.", needs_human_review=False)
    fixed = apply_guardrails(wrong, claim, Toolbox())
    assert fixed.route == Route.REFER_TO_INVESTIGATOR
    assert fixed.needs_human_review and fixed.guardrail_overrides


def test_guardrails_stop_a_wrong_decline():
    wrong = TriageDecision(claim_id="CLM-1001", route=Route.NOT_COVERED, reasons=["unsure"], summary="Decline.")
    fixed = apply_guardrails(wrong, make_claim(), Toolbox())
    assert fixed.route == Route.STANDARD_REVIEW and fixed.covered is True
