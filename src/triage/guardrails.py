"""Deterministic checks applied after the agent answers. The LLM proposes a
route and explains it; these rules make sure the route never contradicts the
facts returned by the tools. Every change is recorded as an override."""

from __future__ import annotations

from .schemas import ClaimExtract, Route, TriageDecision
from .tools import FAST_TRACK_MAX_AMOUNT, Toolbox


def apply_guardrails(decision: TriageDecision, claim: ClaimExtract, tools: Toolbox) -> TriageDecision:
    coverage = tools.check_coverage(claim.policy_id, claim.claim_type,
                                    claim.incident_date.isoformat(), claim.amount_claimed)
    signals = tools.fraud_signals(claim.policy_id, claim.incident_date.isoformat(),
                                  claim.report_date.isoformat(), claim.amount_claimed)
    covered, flags = coverage["covered"], signals["flags"]
    overrides: list[str] = []
    route = decision.route

    if not covered and route != Route.NOT_COVERED:
        overrides.append(f"{route.value} -> NOT_COVERED: tools show the claim is not covered")
        route = Route.NOT_COVERED
    elif covered and route == Route.NOT_COVERED:
        overrides.append("NOT_COVERED -> STANDARD_REVIEW: tools show the claim is covered")
        route = Route.STANDARD_REVIEW
    if covered and flags and route in (Route.FAST_TRACK, Route.STANDARD_REVIEW):
        overrides.append(f"{route.value} -> REFER_TO_INVESTIGATOR: risk flags {flags}")
        route = Route.REFER_TO_INVESTIGATOR
    if route == Route.FAST_TRACK and claim.amount_claimed > FAST_TRACK_MAX_AMOUNT:
        overrides.append(f"FAST_TRACK -> STANDARD_REVIEW: amount above {FAST_TRACK_MAX_AMOUNT}")
        route = Route.STANDARD_REVIEW

    payout = tools.estimate_payout(claim.policy_id, claim.amount_claimed).get("estimated_payout")
    return decision.model_copy(update={
        "route": route,
        "covered": covered,
        "risk_flags": sorted(set(flags)),
        "estimated_payout": payout if covered else None,
        "needs_human_review": route != Route.FAST_TRACK,
        "guardrail_overrides": decision.guardrail_overrides + overrides,
    })
