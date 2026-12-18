"""A deterministic stand-in for a real model, used for tests and CI so the
pipeline can run without an API key. It follows the same JSON protocol as a
real model but only understands the structured claim form, not free-text
emails, which is exactly where a real LLM earns its place."""

from __future__ import annotations

import json
import re
from datetime import datetime

from .tools import FAST_TRACK_MAX_AMOUNT

FIELDS = {
    "claim_id": r"Claim reference:\s*(\S+)",
    "policy_id": r"Policy number:\s*(\S+)",
    "claimant_name": r"Policyholder:\s*(.+)",
    "claim_type": r"Type of claim:\s*(\w+)",
    "incident_date": r"Date of incident:\s*(.+)",
    "report_date": r"Date reported:\s*(.+)",
    "amount_claimed": r"Amount claimed[^:]*:\s*(.+)",
}
TOOL_ORDER = ["get_policy", "check_coverage", "get_claim_history", "fraud_signals", "estimate_payout"]


def _iso(text: str) -> str:
    text = text.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d %B %Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"unrecognised date: {text}")


class MockLLM:
    name = "mock"
    model = "rule-based-mock"

    def complete(self, system, messages):
        if "TASK: EXTRACTION" in system:
            return self._extract(messages[-1]["content"])
        return self._triage(messages)

    def _extract(self, document: str) -> str:
        found = {}
        for key, pattern in FIELDS.items():
            match = re.search(pattern, document)
            if not match:
                return "I could not find the claim form fields in this document."
            found[key] = match.group(1).strip()
        found["claim_type"] = found["claim_type"].lower()
        found["incident_date"] = _iso(found["incident_date"])
        found["report_date"] = _iso(found["report_date"])
        found["amount_claimed"] = float(re.sub(r"[^\d.]", "", found["amount_claimed"]))
        what = re.search(r"What happened:\s*(.+)", document, re.S)
        found["description"] = what.group(1).strip().split("\n\n")[0] if what else ""
        return json.dumps(found)

    def _triage(self, messages) -> str:
        claim = json.loads(messages[0]["content"].split("\n", 1)[1])
        results = {}
        for m in messages:
            if m["role"] == "user" and m["content"].startswith("TOOL_RESULT "):
                header, body = m["content"].split("\n", 1)
                results[header.split()[1].rstrip(":")] = json.loads(body)

        args = {
            "get_policy": {"policy_id": claim["policy_id"]},
            "check_coverage": {"policy_id": claim["policy_id"], "claim_type": claim["claim_type"],
                               "incident_date": claim["incident_date"], "amount": claim["amount_claimed"]},
            "get_claim_history": {"policy_id": claim["policy_id"]},
            "fraud_signals": {"policy_id": claim["policy_id"], "incident_date": claim["incident_date"],
                              "report_date": claim["report_date"], "amount": claim["amount_claimed"]},
            "estimate_payout": {"policy_id": claim["policy_id"], "amount": claim["amount_claimed"]},
        }
        for tool in TOOL_ORDER:
            if tool not in results:
                return json.dumps({"thought": f"next I need {tool}", "tool": tool, "args": args[tool]})

        covered = results["check_coverage"]["covered"]
        flags = results["fraud_signals"]["flags"]
        if not covered:
            route = "NOT_COVERED"
        elif flags:
            route = "REFER_TO_INVESTIGATOR"
        elif claim["amount_claimed"] <= FAST_TRACK_MAX_AMOUNT:
            route = "FAST_TRACK"
        else:
            route = "STANDARD_REVIEW"
        return json.dumps({"final": {
            "route": route,
            "covered": covered,
            "estimated_payout": results["estimate_payout"].get("estimated_payout") if covered else None,
            "risk_flags": flags,
            "reasons": results["check_coverage"]["reasons"] + results["fraud_signals"]["details"],
            "summary": f"Mock decision: {route.replace('_', ' ').lower()}.",
        }})
