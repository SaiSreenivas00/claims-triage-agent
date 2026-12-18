from triage.tools import Toolbox

tools = Toolbox()


def test_policy_lookup_and_unknown_policy():
    assert tools.get_policy("POL-2001")["holder_name"] == "Amelia Hart"
    assert "error" in tools.get_policy("POL-9999")


def test_coverage_rules():
    assert tools.check_coverage("POL-2001", "home", "2026-03-14", 2450)["covered"] is True
    lapsed = tools.check_coverage("POL-2005", "motor", "2026-05-10", 3200)
    assert lapsed["covered"] is False and "outside the policy period" in lapsed["reasons"][0]
    wrong_type = tools.check_coverage("POL-2002", "home", "2026-07-19", 4750)
    assert wrong_type["covered"] is False
    assert tools.check_coverage("POL-2001", "home", "2026-03-14", 100)["covered"] is False


def test_fraud_signals():
    assert sorted(tools.fraud_signals("POL-2004", "2026-03-05", "2026-03-06", 18500)["flags"]) == [
        "NEAR_LIMIT", "NEW_POLICY"]
    assert tools.fraud_signals("POL-2006", "2026-06-01", "2026-06-02", 1200)["flags"] == ["FREQUENT_CLAIMS"]
    assert tools.fraud_signals("POL-2007", "2026-04-18", "2026-06-30", 950)["flags"] == ["LATE_REPORT"]
    assert tools.fraud_signals("POL-2001", "2026-03-14", "2026-03-16", 2450)["flags"] == []


def test_payout_applies_limit_and_excess():
    assert tools.estimate_payout("POL-2001", 2450)["estimated_payout"] == 2200
    assert tools.estimate_payout("POL-2003", 9000)["estimated_payout"] == 4900


def test_bad_tool_calls_return_errors_not_exceptions():
    assert "unknown tool" in tools.call("delete_everything", {})["error"]
    assert "bad arguments" in tools.call("get_policy", {"wrong": 1})["error"]
