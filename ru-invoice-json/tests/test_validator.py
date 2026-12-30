# Powered by Heli
"""Офлайн-тесты валидатора, датасета, --dry-run и генератора отчёта (без сети и ключа)."""
from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import report  # noqa: E402
import validator  # noqa: E402


def _normalize_inn_digits(raw: str) -> str:
    """Нормализация частых OCR-опечаток для проверки контрольной цифры в dataset/."""
    table = str.maketrans({"l": "1", "I": "1", "O": "0", "З": "3"})
    return re.sub(r"\s+", "", raw.translate(table))


class TestValidatorOffline(unittest.TestCase):
    def test_expected_all_ok(self) -> None:
        self.assertEqual(validator.check_expected(), 0)
        exp_files = sorted((ROOT / "expected").glob("doc*.json"))
        self.assertEqual(len(exp_files), 10)
        for p in exp_files:
            gold = json.loads(p.read_text(encoding="utf-8"))
            self.assertTrue((ROOT / "dataset" / (p.stem + ".txt")).is_file())
            res = validator.validate(json.dumps(gold, ensure_ascii=False), gold)
            self.assertTrue(res["full_pass"], f"{p.stem}: {res['problems']}")
            line_sum = sum(Decimal(str(it["line_total"])) for it in gold["items"])
            self.assertLessEqual(abs(line_sum - Decimal(str(gold["total_with_vat"]))), Decimal("0.01"))
            self.assertLessEqual(
                abs(Decimal(str(gold["subtotal_without_vat"])) + Decimal(str(gold["vat_total"])) - Decimal(str(gold["total_with_vat"]))),
                Decimal("0.01"),
            )

    def test_inn_checksums_and_kpp_prefixes(self) -> None:
        self.assertFalse(validator.is_valid_inn("0012345670"))
        self.assertFalse(validator.is_valid_inn("001234567890"))
        self.assertFalse(validator.is_valid_inn("12345"))
        self.assertFalse(validator.is_valid_inn(None))

        for p in sorted((ROOT / "expected").glob("doc*.json")):
            gold = json.loads(p.read_text(encoding="utf-8"))
            for field in ("seller_inn", "buyer_inn"):
                val = gold[field]
                self.assertTrue(val.startswith("00"), f"{p.stem} {field}")
                self.assertTrue(validator.is_valid_inn(val), f"{p.stem} {field}")
            if gold.get("seller_kpp") is not None:
                self.assertRegex(gold["seller_kpp"], r"^00\d{7}$")

        # Проверка ИНН/КПП в текстах dataset/, включая ИНН/КПП грузополучателя doc10
        doc10 = (ROOT / "dataset" / "doc10_noisy_scan_multi_inn.txt").read_text(encoding="utf-8")
        m_cons = re.search(r"ИНН/КПП грузополучателя:\s*([0-9lIOЗ ]+)\s*/\s*(\d{9})", doc10)
        self.assertIsNotNone(m_cons, "не найден ИНН/КПП грузополучателя в doc10")
        cons_inn = _normalize_inn_digits(m_cons.group(1))
        cons_kpp = m_cons.group(2)
        self.assertTrue(cons_inn.startswith("00"))
        self.assertTrue(validator.is_valid_inn(cons_inn))
        self.assertEqual(cons_kpp[:4], cons_inn[:4])

        # Проверка всех явных 10/12-значных ИНН после слова ИНН в dataset/
        for p in sorted((ROOT / "dataset").glob("doc*.txt")):
            text = p.read_text(encoding="utf-8")
            for m in re.finditer(r"ИНН(?:/КПП[^:\n]*)?[:\s]+([0-9lIOЗ][0-9lIOЗ ]{8,14}[0-9lIOЗ])", text):
                inn = _normalize_inn_digits(m.group(1))
                if len(inn) in (10, 12):
                    self.assertTrue(inn.startswith("00"), f"{p.name}: {inn}")
                    self.assertTrue(validator.is_valid_inn(inn), f"{p.name}: bad checksum {inn}")

    def test_arithmetic_tolerance(self) -> None:
        gold = json.loads((ROOT / "expected" / "doc01_upd_status1_ocr.json").read_text(encoding="utf-8"))

        bad = copy.deepcopy(gold)
        bad["items"][0]["line_total"] = round(bad["items"][0]["line_total"] + 0.02, 2)
        res_bad = validator.validate(json.dumps(bad, ensure_ascii=False), gold)
        self.assertFalse(res_bad["items_ok"])

        ok = copy.deepcopy(gold)
        ok["items"][0]["line_total"] = ok["items"][0]["line_total"] + 0.005
        res_ok = validator.validate(json.dumps(ok, ensure_ascii=False), gold)
        self.assertTrue(res_ok["items_ok"])

    def test_negative_cases(self) -> None:
        gold = json.loads((ROOT / "expected" / "doc01_upd_status1_ocr.json").read_text(encoding="utf-8"))

        res_plain = validator.validate("Это не JSON ответ", gold)
        self.assertFalse(res_plain["valid_json"])
        self.assertFalse(res_plain["full_pass"])

        wrapped = "```json\n" + json.dumps(gold, ensure_ascii=False) + "\n```"
        res_wrap = validator.validate(wrapped, gold)
        self.assertTrue(res_wrap["valid_json"])
        self.assertTrue(res_wrap["markdown_wrapped"])
        self.assertTrue(res_wrap["full_pass"])

        bad_inn = copy.deepcopy(gold)
        bad_inn["seller_inn"] = "0012345670"
        res_inn = validator.validate(json.dumps(bad_inn, ensure_ascii=False), gold)
        self.assertFalse(res_inn["ids_ok"])

        bad_qty = copy.deepcopy(gold)
        bad_qty["items"][0]["qty"] = bad_qty["items"][0]["qty"] + 1
        res_qty = validator.validate(json.dumps(bad_qty, ensure_ascii=False), gold)
        self.assertFalse(res_qty["items_ok"])

        bad_cur = copy.deepcopy(gold)
        bad_cur["currency"] = "USD"
        res_cur = validator.validate(json.dumps(bad_cur, ensure_ascii=False), gold)
        self.assertFalse(res_cur["schema_ok"])

    def test_dry_run_without_key(self) -> None:
        if os.environ.get("RU_INVOICE_DRY_RUN_NESTED"):
            return
        env = {k: v for k, v in os.environ.items() if k != "HELI_API_KEY"}
        env["RU_INVOICE_DRY_RUN_NESTED"] = "1"
        proc = subprocess.run(
            [sys.executable, str(ROOT / "run_benchmark.py"), "--dry-run"],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("ALL OK", proc.stdout)

    def test_report_smoke_no_ocr(self) -> None:
        gold = json.loads((ROOT / "expected" / "doc01_upd_status1_ocr.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="ru-inv-rep-") as tmp:
            run_dir = Path(tmp) / "run"
            out_dir = Path(tmp) / "out"
            run_dir.mkdir()
            (run_dir / "prices_snapshot.json").write_text(json.dumps({
                "source": "https://getheli.ru/v1/models",
                "snapshot_at_msk": "2026-12-30 10:00:00 МСК",
                "catalog_models_total": 1,
                "catalog_free_models": 0,
                "models": {
                    "test/model": {
                        "currency": "RUB",
                        "input_per_1m": 1.0,
                        "output_per_1m": 2.0,
                        "cache_read_per_1m": None,
                        "context_length": 32000,
                    }
                },
            }), encoding="utf-8")
            (run_dir / "meta.json").write_text(json.dumps({
                "started_at_msk": "2026-12-30 10:00:00 МСК",
                "finished_at_msk": "2026-12-30 10:00:05 МСК",
                "notes": [],
                "stopped": None,
            }), encoding="utf-8")
            resp_name = "test__model__run1__doc01_upd_status1_ocr.response.txt"
            (run_dir / resp_name).write_text(json.dumps(gold, ensure_ascii=False), encoding="utf-8")
            rec = {
                "model": "test/model",
                "run": 1,
                "doc": "doc01_upd_status1_ocr",
                "http_status": 200,
                "latency_sec": 1.23,
                "prompt_tokens": 100,
                "completion_tokens": 50,
                "reasoning_tokens": 0,
                "usage_cost_rub": 0.001,
                "catalog_cost_rub": 0.0002,
                "response_file": resp_name,
            }
            (run_dir / "index.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")

            report.build_report(run_dir, out_dir=out_dir)
            summary_md = (out_dir / "SUMMARY.md").read_text(encoding="utf-8")
            results_json = (out_dir / "results.json").read_text(encoding="utf-8")
            self.assertNotIn("mistral", summary_md.lower())
            self.assertNotIn("+ ocr", summary_md.lower())
            self.assertNotIn("mistral", results_json.lower())
            self.assertIn("Powered by Heli", summary_md)


if __name__ == "__main__":
    unittest.main()
