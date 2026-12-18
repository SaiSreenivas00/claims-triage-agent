"""Tools the agent can call. Each tool is plain, deterministic Python backed
by SQL, so its answers can be tested and trusted. The LLM decides which tools
to call and explains the result; it never invents policy facts itself."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any


def _find_data_dir() -> Path:
    """Data folder: $TRIAGE_DATA_DIR, the repo's data/ (editable install), or ./data."""
    if os.getenv("TRIAGE_DATA_DIR"):
        return Path(os.environ["TRIAGE_DATA_DIR"])
    repo_data = Path(__file__).resolve().parents[2] / "data"
    return repo_data if repo_data.exists() else Path.cwd() / "data"


DATA_DIR = _find_data_dir()

# Business rules, kept in one place so they are easy to review and change.
FAST_TRACK_MAX_AMOUNT = 5000
NEW_POLICY_DAYS = 30
LATE_REPORT_DAYS = 30
NEAR_LIMIT_RATIO = 0.9
FREQUENT_CLAIMS_COUNT = 2


def connect(schema_path: Path | None = None) -> sqlite3.Connection:
    """Build an in-memory SQLite database from the schema and seed file."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript((schema_path or DATA_DIR / "schema.sql").read_text())
    return conn


def _to_date(value: str | date) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value))


class Toolbox:
    def __init__(self, conn: sqlite3.Connection | None = None):
        self.conn = conn or connect()
        self.registry: dict[str, Callable[..., dict[str, Any]]] = {
            "get_policy": self.get_policy,
            "check_coverage": self.check_coverage,
            "get_claim_history": self.get_claim_history,
            "fraud_signals": self.fraud_signals,
            "estimate_payout": self.estimate_payout,
        }

    # ---- tools ---------------------------------------------------------

    def get_policy(self, policy_id: str) -> dict[str, Any]:
        row = self.conn.execute(
            "SELECT * FROM policies WHERE policy_id = ?", (policy_id,)
        ).fetchone()
        if row is None:
            return {"error": f"policy {policy_id} not found"}
        return dict(row)

    def check_coverage(
        self, policy_id: str, claim_type: str, incident_date: str, amount: float
    ) -> dict[str, Any]:
        policy = self.get_policy(policy_id)
        if "error" in policy:
            return {"covered": False, "reasons": [policy["error"]]}
        reasons = []
        incident = _to_date(incident_date)
        if not (_to_date(policy["start_date"]) <= incident <= _to_date(policy["end_date"])):
            reasons.append(
                f"incident date {incident} is outside the policy period "
                f"{policy['start_date']} to {policy['end_date']}"
            )
        if claim_type != policy["cover_type"]:
            reasons.append(
                f"claim type '{claim_type}' does not match cover type '{policy['cover_type']}'"
            )
        if float(amount) <= policy["excess"]:
            reasons.append(f"amount {amount} is not above the excess of {policy['excess']}")
        return {
            "covered": not reasons,
            "reasons": reasons or ["claim is within the policy period, cover type and excess"],
            "cover_limit": policy["cover_limit"],
            "excess": policy["excess"],
        }

    def get_claim_history(self, policy_id: str) -> dict[str, Any]:
        rows = self.conn.execute(
            "SELECT claim_id, incident_date, amount, outcome FROM claims_history "
            "WHERE policy_id = ? ORDER BY incident_date",
            (policy_id,),
        ).fetchall()
        return {"policy_id": policy_id, "previous_claims": [dict(r) for r in rows]}

    def fraud_signals(
        self, policy_id: str, incident_date: str, report_date: str, amount: float
    ) -> dict[str, Any]:
        policy = self.get_policy(policy_id)
        if "error" in policy:
            return {"flags": [], "details": [policy["error"]]}
        incident, reported = _to_date(incident_date), _to_date(report_date)
        flags, details = [], []

        days_since_start = (incident - _to_date(policy["start_date"])).days
        if 0 <= days_since_start <= NEW_POLICY_DAYS:
            flags.append("NEW_POLICY")
            details.append(f"incident {days_since_start} days after the policy started")

        delay = (reported - incident).days
        if delay > LATE_REPORT_DAYS:
            flags.append("LATE_REPORT")
            details.append(f"reported {delay} days after the incident")

        if float(amount) >= NEAR_LIMIT_RATIO * policy["cover_limit"]:
            flags.append("NEAR_LIMIT")
            details.append(f"amount is {float(amount) / policy['cover_limit']:.0%} of the cover limit")

        window_start = (incident - timedelta(days=365)).isoformat()
        recent = self.conn.execute(
            "SELECT COUNT(*) FROM claims_history WHERE policy_id = ? "
            "AND incident_date >= ? AND incident_date < ?",
            (policy_id, window_start, incident.isoformat()),
        ).fetchone()[0]
        if recent >= FREQUENT_CLAIMS_COUNT:
            flags.append("FREQUENT_CLAIMS")
            details.append(f"{recent} claims in the 12 months before this incident")

        return {"flags": flags, "details": details or ["no risk signals found"]}

    def estimate_payout(self, policy_id: str, amount: float) -> dict[str, Any]:
        policy = self.get_policy(policy_id)
        if "error" in policy:
            return policy
        payout = max(0.0, min(float(amount), policy["cover_limit"]) - policy["excess"])
        return {"estimated_payout": round(payout, 2), "excess": policy["excess"],
                "cover_limit": policy["cover_limit"]}

    # ---- dispatch ------------------------------------------------------

    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Run a tool by name. Bad names or arguments come back as an error the
        agent can read and correct, instead of crashing the run."""
        tool = self.registry.get(name)
        if tool is None:
            return {"error": f"unknown tool '{name}'. Available: {sorted(self.registry)}"}
        try:
            return tool(**args)
        except (TypeError, ValueError) as exc:
            return {"error": f"bad arguments for {name}: {exc}"}


TOOL_SPECS = """\
get_policy(policy_id: str) -> policy details
check_coverage(policy_id: str, claim_type: str, incident_date: "YYYY-MM-DD", amount: float) -> covered yes/no with reasons
get_claim_history(policy_id: str) -> previous claims on this policy
fraud_signals(policy_id: str, incident_date: "YYYY-MM-DD", report_date: "YYYY-MM-DD", amount: float) -> risk flags
estimate_payout(policy_id: str, amount: float) -> estimated payout after limit and excess"""
