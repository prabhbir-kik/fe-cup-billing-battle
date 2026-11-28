# Break test: injected faults

The October exports with five deliberate faults. A rerun must flag each one.

- B1 product_usage.csv: deleted record ur_4bc9fc816b7d07 (Cedar, 2026-10-20, 2618 runs)
- B2 product_usage.csv: repeated record ur_da5afb378d36a1 with 2896 runs instead of 2396
- B3 stripe_invoice_lines.csv: Kestrel Oct usage price 6.00 -> 5.00 cents/run (amount 229185)
- B4 product_account_mapping.csv: blanked salesforce_account_id for pa_8106ec036dd8a2 (Highwater Studio)
- B5 netsuite_gl_detail.csv: deleted line 2 of JE-c0acb4eefbab5b (Kestrel reclass)
