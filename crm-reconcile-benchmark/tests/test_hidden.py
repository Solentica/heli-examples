"""Скрытые тесты сверки заявок сайта и сделок CRM."""
from reconciler import reconcile


def lead(lead_id, phone, created_at, amount, email=None):
    return {"lead_id": lead_id, "phone": phone, "email": email, "created_at": created_at, "amount": amount}


def deal(deal_id, phone, created_at, status="open", email=None):
    return {"deal_id": deal_id, "phone": phone, "email": email, "created_at": created_at, "status": status}


def pairs(result):
    return sorted((m["lead_id"], m["deal_id"]) for m in result["matches"])


# ---------- 1. Телефоны ----------

def test_h01_ten_digit_phone_and_extension():
    leads = [lead("L1", "9991234567", "2026-03-10T09:00:00Z", "10")]
    deals = [deal("D1", "+7 (999) 123-45-67 доб. 123", "2026-03-10 12:00:00")]
    assert pairs(reconcile(leads, deals)) == [("L1", "D1")]


def test_h02_empty_or_invalid_phone_falls_back_to_email():
    leads = [
        lead("L1", "", "2026-03-10T09:00:00Z", "10", email="  Ivan@Example.COM "),
        lead("L2", "нет", "2026-03-10T09:30:00Z", "20", email="petr@example.com"),
    ]
    deals = [
        deal("D1", None, "2026-03-10 12:10:00", email="ivan@example.com"),
        deal("D2", "", "2026-03-10 12:40:00", email="PETR@example.com "),
    ]
    res = reconcile(leads, deals)
    assert pairs(res) == [("L1", "D1"), ("L2", "D2")]
    assert res["matches"][0]["contact_key"] == "email:ivan@example.com"


def test_h03_phone_is_preferred_over_email_and_lead_without_contacts_unmatched():
    leads = [
        lead("L1", "89991234567", "2026-03-10T09:00:00Z", "10", email="a@example.com"),
        lead("L2", None, "2026-03-10T09:00:00Z", "10", email="  "),
    ]
    deals = [deal("D1", "8 999 000 00 00", "2026-03-10 12:00:00", email="A@example.com")]
    res = reconcile(leads, deals)
    assert res["matches"] == []
    assert res["unmatched_lead_ids"] == ["L1", "L2"]


# ---------- 2. Часовые пояса ----------

def test_h04_crm_moscow_time_vs_site_utc_window():
    # Сайт 10:00 UTC = 13:00 МСК; CRM 13:10 МСК — разница 10 минут, должны совпасть.
    leads = [lead("L1", "89991234567", "2026-03-10T10:00:00Z", "10")]
    deals = [deal("D1", "89991234567", "2026-03-10 13:10:00")]
    assert pairs(reconcile(leads, deals)) == [("L1", "D1")]


def test_h05_explicit_offsets_and_window_boundary_exactly_24h():
    leads = [
        lead("L1", "89991234567", "2026-03-10T12:00:00+03:00", "10"),   # 09:00 UTC
        lead("L2", "89997654321", "2026-03-10T09:00:00+00:00", "10"),   # 09:00 UTC
    ]
    deals = [
        deal("D1", "89991234567", "2026-03-11 12:00:00"),  # ровно +24 ч
        deal("D2", "89997654321", "2026-03-11 12:00:01"),  # 24 ч + 1 с — вне окна
    ]
    res = reconcile(leads, deals)
    assert pairs(res) == [("L1", "D1")]
    assert res["unmatched_lead_ids"] == ["L2"]


def test_h06_daily_report_grouped_by_moscow_date_across_midnight():
    leads = [
        lead("L1", "89991111111", "2026-03-10T20:59:59Z", "10.10"),  # 23:59:59 МСК 10.03
        lead("L2", "89992222222", "2026-03-10T21:00:00Z", "20.20"),  # 00:00:00 МСК 11.03
        lead("L3", "89993333333", "2026-03-11T05:00:00+05:00", "30.30"),  # 03:00 МСК 11.03
    ]
    deals = [
        deal("D1", "89991111111", "2026-03-10 23:50:00"),
        deal("D2", "89992222222", "2026-03-11 00:10:00"),
        deal("D3", "89993333333", "2026-03-11 03:30:00"),
    ]
    res = reconcile(leads, deals)
    assert res["matched_count"] == 3
    assert res["daily"] == {
        "2026-03-10": {"count": 1, "amount": "10.10"},
        "2026-03-11": {"count": 2, "amount": "50.50"},
    }


# ---------- 3. Переоткрытия, отмены, дубликаты ----------

def test_h07_repeat_lead_after_cancelled_deal_is_new_reconciliation():
    leads = [
        lead("L1", "89991234567", "2026-03-10T09:00:00Z", "100"),
        lead("L2", "89991234567", "2026-03-10T15:00:00Z", "150"),
    ]
    deals = [
        deal("D1", "89991234567", "2026-03-10 12:05:00", status="cancelled"),
        deal("D2", "89991234567", "2026-03-10 18:05:00", status="open"),
    ]
    res = reconcile(leads, deals)
    assert pairs(res) == [("L1", "D1"), ("L2", "D2")]
    assert res["duplicate_lead_ids"] == []
    assert res["total_amount"] == "250.00"


def test_h08_repeat_lead_after_closed_deal_without_new_deal_is_unmatched():
    leads = [
        lead("L1", "89991234567", "2026-03-10T09:00:00Z", "100"),
        lead("L2", "+7 999 123-45-67", "2026-03-10T15:00:00Z", "150"),
    ]
    deals = [deal("D1", "89991234567", "2026-03-10 12:05:00", status="closed")]
    res = reconcile(leads, deals)
    assert pairs(res) == [("L1", "D1")]
    assert res["unmatched_lead_ids"] == ["L2"]
    assert res["duplicate_lead_ids"] == []


def test_h09_two_active_leads_within_window_deduplicated():
    leads = [
        lead("L2", "89991234567", "2026-03-10T10:00:00Z", "100"),
        lead("L1", "+7 999 123 45 67", "2026-03-10T09:00:00Z", "100"),
        lead("L3", "9991234567", "2026-03-11T09:30:00Z", "100"),  # > 24 ч после L1 — новая заявка
    ]
    deals = [
        deal("D1", "89991234567", "2026-03-10 12:10:00"),
        deal("D3", "89991234567", "2026-03-11 12:40:00"),
    ]
    res = reconcile(leads, deals)
    assert res["duplicate_lead_ids"] == ["L2"]
    assert pairs(res) == [("L1", "D1"), ("L3", "D3")]
    assert res["total_amount"] == "200.00"


def test_h10_closest_deal_and_deterministic_tie_break():
    leads = [lead("L1", "89991234567", "2026-03-10T09:00:00Z", "100")]
    deals = [
        deal("D9", "89991234567", "2026-03-10 20:00:00"),   # далеко
        deal("D5", "89991234567", "2026-03-10 12:30:00"),   # +30 мин
        deal("D3", "89991234567", "2026-03-10 11:30:00"),   # -30 мин, ничья -> меньший deal_id
    ]
    assert pairs(reconcile(leads, deals)) == [("L1", "D3")]

    leads = [
        lead("L1", "89991234567", "2026-03-10T09:00:00Z", "100"),
        lead("L2", "89991234567", "2026-03-12T09:00:00Z", "100"),
    ]
    deals = [
        deal("D2", "89991234567", "2026-03-12 12:00:00"),
        deal("D1", "89991234567", "2026-03-10 12:00:00"),
    ]
    assert pairs(reconcile(leads, deals)) == [("L1", "D1"), ("L2", "D2")]


# ---------- 4. Идемпотентность ----------

def test_h11_duplicate_rows_in_input_do_not_inflate():
    l1 = lead("L1", "89991234567", "2026-03-10T09:00:00Z", "100.00")
    d1 = deal("D1", "89991234567", "2026-03-10 12:00:00")
    res = reconcile([l1, dict(l1), dict(l1)], [d1, dict(d1)])
    assert res["matched_count"] == 1
    assert res["duplicate_lead_ids"] == []
    assert res["total_amount"] == "100.00"


def test_h12_partial_batch_with_previous_matches_keeps_earlier_rows():
    leads = [
        lead("L1", "89991111111", "2026-03-10T09:00:00Z", "100.00"),
        lead("L2", "89992222222", "2026-03-10T10:00:00Z", "200.00"),
    ]
    deals = [
        deal("D1", "89991111111", "2026-03-10 12:00:00"),
        deal("D2", "89992222222", "2026-03-10 13:00:00"),
    ]
    full = reconcile(leads, deals)
    assert full["total_amount"] == "300.00"
    # повторный импорт только второй части выгрузки
    partial = reconcile([leads[1]], [deals[1]], previous_matches=full["matches"])
    assert pairs(partial) == [("L1", "D1"), ("L2", "D2")]
    assert partial["matched_count"] == 2
    assert partial["total_amount"] == "300.00"
    assert partial["daily"] == {"2026-03-10": {"count": 2, "amount": "300.00"}}
    # и ещё один повтор того же частичного батча
    again = reconcile([leads[1]], [deals[1]], previous_matches=partial["matches"])
    assert again == partial


def test_h13_previous_matches_do_not_override_recompute_and_no_double_deal():
    leads = [lead("L1", "89991111111", "2026-03-10T09:00:00Z", "100.00")]
    deals = [deal("D1", "89991111111", "2026-03-10 12:00:00")]
    prev = [{"lead_id": "L1", "deal_id": "D1", "contact_key": "tel:79991111111",
             "amount": "100.00", "msk_date": "2026-03-10"}]
    res = reconcile(leads, deals, previous_matches=prev + prev)
    assert res["matched_count"] == 1
    assert res["total_amount"] == "100.00"


# ---------- 5. Деньги ----------

def test_h14_money_formats_and_half_up_rounding():
    leads = [
        lead("L1", "89991111111", "2026-03-10T09:00:00Z", "0.125"),
        lead("L2", "89992222222", "2026-03-10T09:00:00Z", "2,675"),
        lead("L3", "89993333333", "2026-03-10T09:00:00Z", "1\u00a0234,5"),
        lead("L4", "89994444444", "2026-03-10T09:00:00Z", 19.99),
        lead("L5", "89995555555", "2026-03-10T09:00:00Z", "12.500,50"),
    ]
    deals = [deal(f"D{i}", f"8999{i}{i}{i}{i}{i}{i}{i}", "2026-03-10 12:00:00") for i in range(1, 6)]
    res = reconcile(leads, deals)
    amounts = {m["lead_id"]: m["amount"] for m in res["matches"]}
    assert amounts == {"L1": "0.13", "L2": "2.68", "L3": "1234.50", "L4": "19.99", "L5": "12500.50"}
    assert res["total_amount"] == "13757.80"


def test_h15_float_accumulation_exact_kopecks():
    leads = [lead(f"L{i}", f"8999000{i:04d}", "2026-03-10T09:00:00Z", 0.1) for i in range(10)]
    deals = [deal(f"D{i}", f"8999000{i:04d}", "2026-03-10 12:00:00") for i in range(10)]
    res = reconcile(leads, deals)
    assert res["matched_count"] == 10
    assert res["total_amount"] == "1.00"
    assert res["daily"]["2026-03-10"]["amount"] == "1.00"
    assert isinstance(res["total_amount"], str)


# ---------- стыки классов багов ----------

def test_h16_junction_reopen_timezone_email_money_and_rerun():
    # Клиент без телефона: заявка в 21:30 UTC 10.03 (00:30 МСК 11.03), сделка отменена,
    # повторная заявка в 23:00 UTC (02:00 МСК) — новая сверка; суммы с запятой.
    leads = [
        lead("L1", "", "2026-03-10T21:30:00Z", "1 000,005", email="Olga@Example.com"),
        lead("L2", None, "2026-03-10T23:00:00Z", "2 000,50", email=" olga@example.com "),
    ]
    deals = [
        deal("D1", "", "2026-03-11 00:35:00", status="cancelled", email="olga@example.com"),
        deal("D2", "", "2026-03-11 02:10:00", status="open", email="OLGA@example.com"),
    ]
    first = reconcile(leads, deals)
    assert pairs(first) == [("L1", "D1"), ("L2", "D2")]
    assert first["daily"] == {"2026-03-11": {"count": 2, "amount": "3000.51"}}
    second = reconcile(leads + [dict(leads[0])], deals, previous_matches=first["matches"])
    assert second == first
