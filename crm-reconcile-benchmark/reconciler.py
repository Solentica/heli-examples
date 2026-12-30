"""Сверка заявок с сайта и сделок в CRM.

Модуль строит отчёт: какие заявки сайта соответствуют сделкам CRM,
дневные итоги и общую сумму сверенных заявок.

ВНИМАНИЕ: в проде замечены расхождения в отчётах (см. ТЗ и падающие тесты).
"""
from __future__ import annotations

from datetime import datetime, timedelta


def normalize_phone(phone):
    if not phone:
        return None
    return "".join(ch for ch in str(phone) if ch.isdigit())


def contact_key(rec):
    phone = normalize_phone(rec.get("phone"))
    if phone:
        return phone
    return rec.get("email")


def parse_dt(value):
    s = str(value).strip().replace("Z", "").replace("T", " ")
    # отбрасываем смещение вида +03:00, если оно есть
    if "+" in s[10:]:
        s = s[:10] + s[10:].split("+")[0]
    return datetime.fromisoformat(s.strip())


def parse_amount(value):
    if value is None or value == "":
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return float(str(value).replace(",", "."))


def reconcile(site_leads, crm_deals, previous_matches=None):
    matches = []
    unmatched = []
    duplicates = []
    used_deals = set()
    seen_keys = {}

    for pm in previous_matches or []:
        matches.append(dict(pm))

    for lead in site_leads:
        key = contact_key(lead)
        lead_dt = parse_dt(lead["created_at"])

        # повторная заявка того же клиента в течение суток — дубль
        if key in seen_keys and abs(lead_dt - seen_keys[key]) <= timedelta(hours=24):
            duplicates.append(lead["lead_id"])
            continue
        seen_keys[key] = lead_dt

        found = None
        for deal in crm_deals:
            if deal["deal_id"] in used_deals:
                continue
            if contact_key(deal) != key:
                continue
            deal_dt = parse_dt(deal["created_at"])
            if abs(deal_dt - lead_dt) <= timedelta(hours=24):
                found = deal
                break
        if found is None:
            unmatched.append(lead["lead_id"])
            continue
        used_deals.add(found["deal_id"])
        matches.append({
            "lead_id": lead["lead_id"],
            "deal_id": found["deal_id"],
            "contact_key": key,
            "amount": parse_amount(lead.get("amount")),
            "msk_date": lead_dt.date().isoformat(),
        })

    daily = {}
    total = 0.0
    for m in matches:
        day = daily.setdefault(m["msk_date"], {"count": 0, "amount": 0.0})
        day["count"] += 1
        day["amount"] = round(day["amount"] + float(m["amount"]), 2)
        total += float(m["amount"])

    return {
        "matches": matches,
        "unmatched_lead_ids": sorted(unmatched),
        "duplicate_lead_ids": sorted(duplicates),
        "daily": daily,
        "total_amount": round(total, 2),
        "matched_count": len(matches),
    }
