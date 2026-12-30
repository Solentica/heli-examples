#!/usr/bin/env python3
# Powered by Heli
"""Строгий валидатор ответов моделей для бенчмарка извлечения JSON из RU-документов.

Критерии:
  valid_json — ответ разбирается json.loads (markdown-обёртка ```json ... ``` допускается,
               но отмечается флагом markdown_wrapped; текст вокруг JSON = невалидно);
  schema_ok  — все обязательные поля, типы, enum doc_type, currency == "RUB",
               ИНН 10/12 цифр, КПП 9 цифр, дата YYYY-MM-DD, vat_rate ∈ {20, 10, 0, null};
  ids_ok     — doc_date, seller_inn, buyer_inn совпадают с эталоном (+ seller_kpp, если он есть в эталоне);
  items_ok   — число позиций совпадает, line_total каждой позиции совпадает по порядку (±0,01 ₽),
               qty совпадает (ловит правки количества из чата), знаки скидок/возвратов сохранены;
  math_ok    — сумма line_total по строкам = total_with_vat модели (±0,01 ₽),
               total_with_vat = эталон, vat_total = эталон;
  full_pass  — все пять критериев.

Запуск проверки эталонов: python3 validator.py --check-expected
Проверка папки с ответами:  python3 validator.py runs/<дата-время>/
"""
from __future__ import annotations

import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CENT = Decimal("0.01")
DOC_TYPES = {"upd", "torg12", "invoice", "act", "quote", "chat_order"}
TOP_FIELDS = [
    "doc_type", "doc_number", "doc_date", "seller_name", "seller_inn", "seller_kpp",
    "buyer_name", "buyer_inn", "currency", "items", "subtotal_without_vat", "vat_total", "total_with_vat",
]
ITEM_FIELDS = ["name", "qty", "unit", "unit_price", "line_total", "vat_rate"]
FENCE_RE = re.compile(r"^\s*```(?:json|JSON)?\s*\n?(.*?)\n?\s*```\s*$", re.S)


def is_valid_inn(inn: str | None) -> bool:
    """Проверка контрольной цифры ИНН РФ (10 или 12 цифр)."""
    if not isinstance(inn, str) or not re.fullmatch(r"\d{10}|\d{12}", inn):
        return False
    digits = [int(ch) for ch in inn]
    if len(digits) == 10:
        weights = (2, 4, 10, 3, 5, 9, 4, 6, 8)
        check = sum(d * w for d, w in zip(digits[:9], weights)) % 11 % 10
        return digits[9] == check
    w11 = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
    w12 = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
    c11 = sum(d * w for d, w in zip(digits[:10], w11)) % 11 % 10
    c12 = sum(d * w for d, w in zip(digits[:11], w12)) % 11 % 10
    return digits[10] == c11 and digits[11] == c12


def dec(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        try:
            return Decimal(str(v))
        except InvalidOperation:
            return None
    return None


def close(a, b) -> bool:
    return a is not None and b is not None and abs(a - b) <= CENT


def is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def parse_answer(text: str):
    raw = (text or "").strip()
    wrapped = False
    try:
        return json.loads(raw), True, False, None
    except (json.JSONDecodeError, TypeError):
        pass
    m = FENCE_RE.match(raw)
    if m:
        wrapped = True
        try:
            return json.loads(m.group(1).strip()), True, True, None
        except json.JSONDecodeError as e:
            return None, False, True, f"markdown-обёртка, но внутри не JSON: {e}"
    try:
        json.loads(raw)
    except json.JSONDecodeError as e:
        return None, False, wrapped, f"json.loads: {e}"
    return None, False, wrapped, "не JSON"


def check_schema(obj) -> list[str]:
    errs = []
    if not isinstance(obj, dict):
        return ["корень ответа не JSON-объект"]
    for f in TOP_FIELDS:
        if f not in obj:
            errs.append(f"нет поля {f}")
    if obj.get("doc_type") not in DOC_TYPES:
        errs.append(f"doc_type={obj.get('doc_type')!r} вне списка")
    for f in ("doc_number", "seller_name", "buyer_name"):
        if f in obj and obj[f] is not None and not isinstance(obj[f], str):
            errs.append(f"{f} не строка/null")
    d = obj.get("doc_date")
    if d is not None and not (isinstance(d, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d)):
        errs.append(f"doc_date={d!r} не YYYY-MM-DD/null")
    for f, pat in (("seller_inn", r"\d{10}|\d{12}"), ("buyer_inn", r"\d{10}|\d{12}"), ("seller_kpp", r"\d{9}")):
        v = obj.get(f)
        if f in obj and v is not None and not (isinstance(v, str) and re.fullmatch(pat, v)):
            errs.append(f"{f}={v!r} не строка нужного формата/null")
    if obj.get("currency") != "RUB":
        errs.append(f"currency={obj.get('currency')!r} != 'RUB'")
    items = obj.get("items")
    if not isinstance(items, list) or not items:
        errs.append("items не непустой список")
    else:
        for i, it in enumerate(items, 1):
            if not isinstance(it, dict):
                errs.append(f"items[{i}] не объект")
                continue
            for f in ITEM_FIELDS:
                if f not in it:
                    errs.append(f"items[{i}] нет поля {f}")
            if not isinstance(it.get("name"), str):
                errs.append(f"items[{i}].name не строка")
            if it.get("unit") is not None and not isinstance(it.get("unit"), str):
                errs.append(f"items[{i}].unit не строка/null")
            for f in ("qty", "unit_price", "line_total"):
                if not is_num(it.get(f)):
                    errs.append(f"items[{i}].{f}={it.get(f)!r} не число")
            vr = it.get("vat_rate")
            if vr is not None and not (is_num(vr) and Decimal(str(vr)) in (Decimal(20), Decimal(10), Decimal(0))):
                errs.append(f"items[{i}].vat_rate={vr!r} не 20/10/0/null")
    if obj.get("subtotal_without_vat") is not None and not is_num(obj.get("subtotal_without_vat")):
        errs.append("subtotal_without_vat не число/null")
    for f in ("vat_total", "total_with_vat"):
        if not is_num(obj.get(f)):
            errs.append(f"{f}={obj.get(f)!r} не число")
    return errs


def validate(text: str, gold: dict) -> dict:
    r = {
        "valid_json": False, "markdown_wrapped": False, "schema_ok": False, "ids_ok": False,
        "items_ok": False, "math_ok": False, "full_pass": False, "problems": [],
    }
    obj, ok, wrapped, err = parse_answer(text)
    r["markdown_wrapped"] = wrapped
    if not ok or not isinstance(obj, dict):
        r["problems"].append(err or "ответ не JSON-объект")
        return r
    r["valid_json"] = True
    r["parsed"] = obj
    serrs = check_schema(obj)
    r["schema_ok"] = not serrs
    r["problems"] += ["schema: " + e for e in serrs]

    # ids
    ids = []
    if obj.get("doc_date") != gold["doc_date"]:
        ids.append(f"doc_date {obj.get('doc_date')!r} != {gold['doc_date']!r}")
    for f in ("seller_inn", "buyer_inn"):
        if str(obj.get(f)) != str(gold[f]):
            ids.append(f"{f} {obj.get(f)!r} != {gold[f]!r}")
    if gold.get("seller_kpp") is not None and str(obj.get("seller_kpp")) != str(gold["seller_kpp"]):
        ids.append(f"seller_kpp {obj.get('seller_kpp')!r} != {gold['seller_kpp']!r}")
    r["ids_ok"] = not ids
    r["problems"] += ["ids: " + e for e in ids]
    if obj.get("doc_type") != gold["doc_type"]:
        r["problems"].append(f"info: doc_type {obj.get('doc_type')!r} != эталон {gold['doc_type']!r}")
    if str(obj.get("doc_number") or "").replace(" ", "") != str(gold.get("doc_number") or "").replace(" ", ""):
        r["problems"].append(f"info: doc_number {obj.get('doc_number')!r} != эталон {gold.get('doc_number')!r}")

    # items
    items = obj.get("items") if isinstance(obj.get("items"), list) else []
    gi = gold["items"]
    ierrs = []
    if len(items) != len(gi):
        ierrs.append(f"позиций {len(items)}, в эталоне {len(gi)}")
    for i, (got, exp) in enumerate(zip(items, gi), 1):
        if not isinstance(got, dict):
            ierrs.append(f"позиция {i} не объект")
            continue
        gl, el = dec(got.get("line_total")), Decimal(str(exp["line_total"]))
        if not close(gl, el):
            ierrs.append(f"позиция {i}: line_total {got.get('line_total')!r} != {exp['line_total']}")
        gq, eq = dec(got.get("qty")), Decimal(str(exp["qty"]))
        if gq is None or gq != eq:
            ierrs.append(f"позиция {i}: qty {got.get('qty')!r} != {exp['qty']}")
    r["items_ok"] = not ierrs
    r["problems"] += ["items: " + e for e in ierrs]
    # vat_rate — информативно
    vr_bad = []
    for i, (got, exp) in enumerate(zip(items, gi), 1):
        if isinstance(got, dict):
            gv = dec(got.get("vat_rate"))
            ev = exp["vat_rate"]
            same = (
                (gv is None and ev is None)
                or (gv is not None and ev is not None and gv == Decimal(ev))
                or (gv == 0 and ev is None)
                or (gv is None and ev == 0)
            )
            if not same:
                vr_bad.append(i)
    r["vat_rates_mismatch_positions"] = vr_bad

    # math
    merrs = []
    line_sum = Decimal(0)
    sums_present = bool(items)
    for it in items:
        v = dec(it.get("line_total")) if isinstance(it, dict) else None
        if v is None:
            sums_present = False
            break
        line_sum += v
    tv, vt = dec(obj.get("total_with_vat")), dec(obj.get("vat_total"))
    r["line_sum"] = float(line_sum) if sums_present else None
    if not (sums_present and close(line_sum, tv)):
        merrs.append(f"сумма line_total {float(line_sum) if sums_present else None} != total_with_vat {obj.get('total_with_vat')!r}")
    if not close(tv, Decimal(str(gold["total_with_vat"]))):
        merrs.append(f"total_with_vat {obj.get('total_with_vat')!r} != эталон {gold['total_with_vat']}")
    if not close(vt, Decimal(str(gold["vat_total"]))):
        merrs.append(f"vat_total {obj.get('vat_total')!r} != эталон {gold['vat_total']}")
    r["math_ok"] = not merrs
    r["problems"] += ["math: " + e for e in merrs]
    sb = dec(obj.get("subtotal_without_vat"))
    r["subtotal_matches_gold"] = gold.get("subtotal_without_vat") is None or close(sb, Decimal(str(gold["subtotal_without_vat"])))

    r["full_pass"] = all(r[k] for k in ("valid_json", "schema_ok", "ids_ok", "items_ok", "math_ok"))
    return r


def check_expected() -> int:
    bad = 0
    for p in sorted((ROOT / "expected").glob("*.json")):
        gold = json.loads(p.read_text(encoding="utf-8"))
        doc = ROOT / "dataset" / (p.stem + ".txt")
        res = validate(json.dumps(gold, ensure_ascii=False), gold)
        s = sum(Decimal(str(i["line_total"])) for i in gold["items"])
        ok = res["full_pass"] and abs(s - Decimal(str(gold["total_with_vat"]))) <= CENT and doc.exists()
        ok2 = abs(Decimal(str(gold["subtotal_without_vat"])) + Decimal(str(gold["vat_total"])) - Decimal(str(gold["total_with_vat"]))) <= CENT
        id_errs = []
        for field in ("seller_inn", "buyer_inn"):
            val = gold.get(field)
            if not (isinstance(val, str) and val.startswith("00") and is_valid_inn(val)):
                id_errs.append(f"некорректный {field}={val!r}")
        kpp = gold.get("seller_kpp")
        if kpp is not None and not (isinstance(kpp, str) and re.fullmatch(r"00\d{7}", kpp)):
            id_errs.append(f"некорректный seller_kpp={kpp!r}")
        ok3 = not id_errs
        status = "OK " if ok and ok2 and ok3 else "BAD"
        if not (ok and ok2 and ok3):
            bad += 1
        probs = res["problems"] + id_errs
        print(
            f"{status} {p.stem}: позиций {len(gold['items'])}, Σ line_total = {s}, total_with_vat = {gold['total_with_vat']}, "
            f"subtotal + vat = {Decimal(str(gold['subtotal_without_vat'])) + Decimal(str(gold['vat_total']))}, "
            f"vat_total = {gold['vat_total']}" + ("" if ok and ok2 and ok3 else f"  problems={probs}")
        )
    print("expected check:", "ALL OK" if bad == 0 else f"{bad} BAD")
    return bad


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--check-expected":
        sys.exit(1 if check_expected() else 0)
    if len(sys.argv) > 1:
        folder = Path(sys.argv[1])
        for f in sorted(folder.glob("*.txt")):
            parts = f.stem.split("__")
            doc = next((x for x in parts if x.startswith("doc")), None)
            if not doc:
                continue
            gold = json.loads((ROOT / "expected" / f"{doc}.json").read_text(encoding="utf-8"))
            res = validate(f.read_text(encoding="utf-8"), gold)
            print(f.name, {k: res[k] for k in ("valid_json", "schema_ok", "ids_ok", "items_ok", "math_ok", "full_pass")}, res["problems"])
