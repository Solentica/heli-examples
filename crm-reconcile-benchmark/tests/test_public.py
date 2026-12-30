"""Открытые тесты сверки заявок сайта и сделок CRM."""
from reconciler import reconcile


def lead(lead_id, phone, created_at, amount, email=None):
    return {"lead_id": lead_id, "phone": phone, "email": email, "created_at": created_at, "amount": amount}


def deal(deal_id, phone, created_at, status="open", email=None):
    return {"deal_id": deal_id, "phone": phone, "email": email, "created_at": created_at, "status": status}


def pairs(result):
    return sorted((m["lead_id"], m["deal_id"]) for m in result["matches"])


def test_same_phone_written_differently_matches():
    leads = [lead("L1", "+7 (999) 123-45-67", "2026-03-10T09:00:00Z", "1000")]
    deals = [deal("D1", "8-999-1234567", "2026-03-10 12:05:00")]
    res = reconcile(leads, deals)
    assert pairs(res) == [("L1", "D1")]
    assert res["unmatched_lead_ids"] == []


def test_amount_with_comma_and_spaces():
    leads = [lead("L1", "89991234567", "2026-03-10T09:00:00Z", "12 500,50")]
    deals = [deal("D1", "+7 999 123 45 67", "2026-03-10 12:00:00")]
    res = reconcile(leads, deals)
    assert res["total_amount"] == "12500.50"
    assert res["matches"][0]["amount"] == "12500.50"


def test_evening_utc_lead_belongs_to_next_moscow_day():
    # 22:30 UTC 10 марта = 01:30 МСК 11 марта
    leads = [lead("L1", "89991234567", "2026-03-10T22:30:00Z", "100.00")]
    deals = [deal("D1", "89991234567", "2026-03-11 01:35:00")]
    res = reconcile(leads, deals)
    assert pairs(res) == [("L1", "D1")]
    assert list(res["daily"].keys()) == ["2026-03-11"]
    assert res["daily"]["2026-03-11"] == {"count": 1, "amount": "100.00"}


def test_rerun_with_previous_matches_is_idempotent():
    leads = [
        lead("L1", "89991234567", "2026-03-10T09:00:00Z", "100.00"),
        lead("L2", "89997654321", "2026-03-10T10:00:00Z", "200.00"),
    ]
    deals = [
        deal("D1", "89991234567", "2026-03-10 12:00:00"),
        deal("D2", "89997654321", "2026-03-10 13:00:00"),
    ]
    first = reconcile(leads, deals)
    assert first["matched_count"] == 2
    second = reconcile(leads, deals, previous_matches=first["matches"])
    assert second["matched_count"] == 2
    assert len(second["matches"]) == 2
    assert second["total_amount"] == "300.00"
    assert second["total_amount"] == first["total_amount"]


def test_basic_unmatched_lead():
    leads = [lead("L1", "89991234567", "2026-03-10T09:00:00Z", "100")]
    deals = [deal("D1", "89990000000", "2026-03-10 12:00:00")]
    res = reconcile(leads, deals)
    assert res["matches"] == []
    assert res["unmatched_lead_ids"] == ["L1"]
    assert res["total_amount"] == "0.00"
