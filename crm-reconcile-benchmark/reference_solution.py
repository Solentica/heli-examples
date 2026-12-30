"""Эталонная сверка заявок сайта и сделок CRM (reference_solution.py).

Публичный контракт модуля:
    reconcile(site_leads, crm_deals, previous_matches=None) -> dict
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

MSK = timezone(timedelta(hours=3))
WINDOW = timedelta(hours=24)
TERMINAL_STATUSES = {"cancelled", "closed", "lost", "canceled"}
CENT = Decimal("0.01")

_EXT_RE = re.compile(r"(доб\.?|ext\.?|extension|x|#)", re.IGNORECASE)


def _q(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_amount(value) -> Decimal:
    """Сумма из int/float/Decimal/строки ('12 500,50', '1 200.5', '12.500,50') -> Decimal с 2 знаками."""
    if value is None or value == "":
        return Decimal("0.00")
    if isinstance(value, Decimal):
        return _q(value)
    if isinstance(value, bool):
        raise ValueError("bad amount")
    if isinstance(value, int):
        return _q(Decimal(value))
    if isinstance(value, float):
        return _q(Decimal(repr(value)))
    s = str(value).strip()
    for ch in ("\u00a0", "\u202f", "\u2009", " "):
        s = s.replace(ch, "")
    s = s.replace("₽", "").replace("руб.", "").replace("руб", "")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return _q(Decimal(s))
    except InvalidOperation as exc:
        raise ValueError(f"bad amount: {value!r}") from exc


def normalize_phone(phone) -> str | None:
    """Российский номер -> '7XXXXXXXXXX' (11 цифр) либо None, если номера нет/он невалиден."""
    if phone is None:
        return None
    s = str(phone).strip()
    if not s:
        return None
    s = _EXT_RE.split(s, maxsplit=1)[0]
    digits = re.sub(r"\D", "", s)
    if len(digits) == 10 and digits[0] == "9":
        digits = "7" + digits
    elif len(digits) == 11 and digits[0] == "8":
        digits = "7" + digits[1:]
    if len(digits) == 11 and digits[0] == "7":
        return digits
    return None


def normalize_email(email) -> str | None:
    if email is None:
        return None
    s = str(email).strip().lower()
    return s or None


def contact_key(rec: dict) -> str | None:
    phone = normalize_phone(rec.get("phone"))
    if phone:
        return "tel:" + phone
    email = normalize_email(rec.get("email"))
    if email:
        return "email:" + email
    return None


def _parse_dt(value, naive_tz) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        s = str(value).strip()
        if s.endswith(("Z", "z")):
            s = s[:-1] + "+00:00"
        s = s.replace(" ", "T", 1)
        dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=naive_tz)
    return dt.astimezone(timezone.utc)


def site_time(lead: dict) -> datetime:
    # Заявки сайта: ISO 8601, без пояса считаются UTC.
    return _parse_dt(lead["created_at"], timezone.utc)


def crm_time(deal: dict) -> datetime:
    # CRM: локальное время Europe/Moscow (UTC+3), если пояс не указан явно.
    return _parse_dt(deal["created_at"], MSK)


def msk_date(dt_utc: datetime) -> str:
    return dt_utc.astimezone(MSK).date().isoformat()


def _dedupe_by_id(records, id_field):
    seen = {}
    for r in records or []:
        rid = str(r[id_field])
        if rid not in seen:
            seen[rid] = r
    return list(seen.values())


def reconcile(site_leads, crm_deals, previous_matches=None) -> dict:
    leads_raw = _dedupe_by_id(site_leads, "lead_id")
    deals_raw = _dedupe_by_id(crm_deals, "deal_id")

    leads = []
    for l in leads_raw:
        leads.append({
            "lead_id": str(l["lead_id"]),
            "key": contact_key(l),
            "t": site_time(l),
            "amount": parse_amount(l.get("amount")),
        })
    deals = []
    for d in deals_raw:
        deals.append({
            "deal_id": str(d["deal_id"]),
            "key": contact_key(d),
            "t": crm_time(d),
            "status": str(d.get("status") or "open").strip().lower(),
        })

    leads.sort(key=lambda x: (x["t"], x["lead_id"]))

    terminal_by_key: dict[str, list[datetime]] = {}
    for d in deals:
        if d["key"] and d["status"] in TERMINAL_STATUSES:
            terminal_by_key.setdefault(d["key"], []).append(d["t"])

    # Дедупликация повторных заявок одного контакта в пределах 24 часов,
    # если между ними нет отменённой/закрытой сделки этого контакта.
    kept: list[dict] = []
    duplicates: list[str] = []
    last_kept_by_key: dict[str, dict] = {}
    no_key: list[dict] = []
    for l in leads:
        if l["key"] is None:
            no_key.append(l)
            continue
        prev = last_kept_by_key.get(l["key"])
        if prev is not None and (l["t"] - prev["t"]) <= WINDOW:
            reopened = any(prev["t"] < tt <= l["t"] for tt in terminal_by_key.get(l["key"], []))
            if not reopened:
                duplicates.append(l["lead_id"])
                continue
        kept.append(l)
        last_kept_by_key[l["key"]] = l

    # Сопоставление: для каждой заявки (в хронологическом порядке) ближайшая по времени
    # свободная сделка того же контакта в окне ±24 часа. Отменённая/закрытая сделка не
    # достаётся повторной заявке, если раньше неё есть другая заявка того же контакта в окне сделки.
    used: set[str] = set()
    matches: list[dict] = []
    unmatched: list[str] = [l["lead_id"] for l in no_key]
    for l in kept:
        best = None
        for d in deals:
            if d["deal_id"] in used or d["key"] != l["key"]:
                continue
            diff = abs(d["t"] - l["t"])
            if diff > WINDOW:
                continue
            if d["status"] in TERMINAL_STATUSES:
                earlier_lead = any(
                    o["key"] == l["key"] and o["lead_id"] != l["lead_id"] and o["t"] < l["t"]
                    and abs(d["t"] - o["t"]) <= WINDOW
                    for o in leads
                )
                if earlier_lead:
                    continue
            cand = (diff, d["deal_id"])
            if best is None or cand < best[0]:
                best = (cand, d)
        if best is None:
            unmatched.append(l["lead_id"])
            continue
        d = best[1]
        used.add(d["deal_id"])
        matches.append({
            "lead_id": l["lead_id"],
            "deal_id": d["deal_id"],
            "contact_key": l["key"],
            "amount": l["amount"],
            "msk_date": msk_date(l["t"]),
        })

    # Идемпотентность: ранее сверенные пары из previous_matches.
    current_lead_ids = {str(l["lead_id"]) for l in leads_raw}
    current_deal_ids = {str(d["deal_id"]) for d in deals_raw}
    matched_leads = {m["lead_id"] for m in matches}
    for pm in previous_matches or []:
        lid = str(pm["lead_id"])
        did = str(pm["deal_id"])
        if lid in matched_leads:
            continue
        if lid in current_lead_ids and did in current_deal_ids:
            # обе записи есть в текущем входе — доверяем пересчёту
            continue
        if did in used:
            continue
        matches.append({
            "lead_id": lid,
            "deal_id": did,
            "contact_key": pm.get("contact_key"),
            "amount": parse_amount(pm.get("amount")),
            "msk_date": pm["msk_date"],
        })
        matched_leads.add(lid)
        used.add(did)

    unmatched = sorted(lid for lid in unmatched if lid not in matched_leads)
    matches.sort(key=lambda m: (m["msk_date"], m["lead_id"], m["deal_id"]))

    daily: dict[str, dict] = {}
    total = Decimal("0.00")
    for m in matches:
        day = daily.setdefault(m["msk_date"], {"count": 0, "amount": Decimal("0.00")})
        day["count"] += 1
        day["amount"] += m["amount"]
        total += m["amount"]

    return {
        "matches": [
            {**m, "amount": f"{_q(m['amount']):.2f}"} for m in matches
        ],
        "unmatched_lead_ids": unmatched,
        "duplicate_lead_ids": sorted(duplicates),
        "daily": {
            k: {"count": v["count"], "amount": f"{_q(v['amount']):.2f}"}
            for k, v in sorted(daily.items())
        },
        "total_amount": f"{_q(total):.2f}",
        "matched_count": len(matches),
    }
