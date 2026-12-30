# Сводка бенчмарка: починка сверки заявок сайта и CRM

Запуск: 2026-12-26 14:01:11 МСК — 2026-12-26 14:09:22 МСК. Цены сняты: 2026-12-26 14:01:10 МСК из https://getheli.ru/v1/models. temperature=0.2.
Исходный reconciler.py: public 0/5, hidden 4/16. Эталон: public 5/5, hidden 16/16.

| Модель | Вход ₽/1M | Выход ₽/1M | Кэш ₽/1M | pass@1 public | Итог public (финал) | Итог hidden (финал) | Ср. попыток | Ср. время попытки, с | Ср. стоимость прогона, ₽ | Сумма за прогоны, ₽ |
|---|---|---|---|---|---|---|---|---|---|---|
| qwen/qwen3-coder-next | 17.09 | 113.94 | 9.97 | 2/3 | 2/3 | 14/16, 14/16, 10/16 (ср. 79%) | 1.67 | 73.6 | 1.0975 | 3.2924 |
| deepseek/deepseek-v4-flash | 11.16 | 22.33 | 2.23 | 2/3 | 3/3 | 11/16, 13/16, 12/16 (ср. 75%) | 1.33 | 17.6 | 0.1832 | 0.5497 |
| deepseek/deepseek-v4.1-flash-1214 | 2.85 | 14.24 | 2.56 | 3/3 | 3/3 | 14/16, 16/16, 14/16 (ср. 92%) | 1.00 | 16.0 | 0.0722 | 0.2167 |

**Общие траты за эксперимент: 4.0589 ₽.** Остановка по бюджету: нет.

## Все попытки

| Модель | Прогон | Попытка | prompt | completion | reasoning | cached | Время, с | Стоимость, ₽ | public | hidden | finish |
|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen/qwen3-coder-next | 1 | 1 | 4708 | 4245 | 0 | 0 | 64.33 | 0.5641 | 5/5 | 14/16 | stop |
| qwen/qwen3-coder-next | 2 | 1 | 4708 | 4426 | 0 | 0 | 69.07 | 0.5848 | 5/5 | 14/16 | stop |
| qwen/qwen3-coder-next | 3 | 1 | 4708 | 5142 | 0 | 4608 | 76.18 | 0.6335 | 4/5 | 10/16 | stop |
| qwen/qwen3-coder-next | 3 | 2 | 10176 | 5140 | 0 | 4608 | 77.24 | 0.7268 | 4/5 | 10/16 | stop |
| qwen/qwen3-coder-next | 3 | 3 | 15642 | 5140 | 0 | 9792 | 81.02 | 0.7833 | 4/5 | 10/16 | stop |
| deepseek/deepseek-v4-flash | 1 | 1 | 4318 | 3557 | 0 | 0 | 12.69 | 0.1276 | 5/5 | 11/16 | stop |
| deepseek/deepseek-v4-flash | 2 | 1 | 4318 | 4172 | 0 | 0 | 24.92 | 0.1414 | 0/5 | 0/16 | stop |
| deepseek/deepseek-v4-flash | 2 | 2 | 10262 | 4029 | 0 | 0 | 17.01 | 0.2045 | 5/5 | 13/16 | stop |
| deepseek/deepseek-v4-flash | 3 | 1 | 4318 | 2895 | 0 | 4096 | 15.73 | 0.0763 | 5/5 | 12/16 | stop |
| deepseek/deepseek-v4.1-flash-1214 | 1 | 1 | 4318 | 3754 | 0 | 0 | 14.62 | 0.0658 | 5/5 | 14/16 | stop |
| deepseek/deepseek-v4.1-flash-1214 | 2 | 1 | 4318 | 3940 | 0 | 0 | 17.16 | 0.0684 | 5/5 | 16/16 | stop |
| deepseek/deepseek-v4.1-flash-1214 | 3 | 1 | 4318 | 4934 | 0 | 4 | 16.34 | 0.0826 | 5/5 | 14/16 | stop |

## Провалы на скрытых тестах (финальная версия каждого прогона)

### qwen/qwen3-coder-next
- run_1 (public 5/5, hidden 14/16): test_h09_two_active_leads_within_window_deduplicated, test_h14_money_formats_and_half_up_rounding
- run_2 (public 5/5, hidden 14/16): test_h01_ten_digit_phone_and_extension, test_h09_two_active_leads_within_window_deduplicated
- run_3 (public 4/5, hidden 10/16): test_h03_phone_is_preferred_over_email_and_lead_without_contacts_unmatched, test_h07_repeat_lead_after_cancelled_deal_is_new_reconciliation, test_h08_repeat_lead_after_closed_deal_without_new_deal_is_unmatched, test_h09_two_active_leads_within_window_deduplicated, test_h14_money_formats_and_half_up_rounding, test_h16_junction_reopen_timezone_email_money_and_rerun

### deepseek/deepseek-v4-flash
- run_1 (public 5/5, hidden 11/16): test_h05_explicit_offsets_and_window_boundary_exactly_24h, test_h07_repeat_lead_after_cancelled_deal_is_new_reconciliation, test_h08_repeat_lead_after_closed_deal_without_new_deal_is_unmatched, test_h09_two_active_leads_within_window_deduplicated, test_h16_junction_reopen_timezone_email_money_and_rerun
- run_2 (public 5/5, hidden 13/16): test_h05_explicit_offsets_and_window_boundary_exactly_24h, test_h09_two_active_leads_within_window_deduplicated, test_h16_junction_reopen_timezone_email_money_and_rerun
- run_3 (public 5/5, hidden 12/16): test_h05_explicit_offsets_and_window_boundary_exactly_24h, test_h07_repeat_lead_after_cancelled_deal_is_new_reconciliation, test_h08_repeat_lead_after_closed_deal_without_new_deal_is_unmatched, test_h16_junction_reopen_timezone_email_money_and_rerun

### deepseek/deepseek-v4.1-flash-1214
- run_1 (public 5/5, hidden 14/16): test_h05_explicit_offsets_and_window_boundary_exactly_24h, test_h16_junction_reopen_timezone_email_money_and_rerun
- run_2 (public 5/5, hidden 16/16): нет провалов
- run_3 (public 5/5, hidden 14/16): test_h05_explicit_offsets_and_window_boundary_exactly_24h, test_h16_junction_reopen_timezone_email_money_and_rerun

