# Cloud FP&A: Budget Variance, Forecast and Month-End Accrual

How much did cloud spend miss budget, why, and what should next year look like?
A finance-style review of 24 months of cloud spend for a fictional payments
company (4 business units, 5 services).

**The data is synthetic**, generated in `build.py` with a fixed seed. Patterns
such as the holiday peak and faster AI/ML growth are built into the generator,
so the results show the method, not findings about any real company.

## Results

| Question | Answer |
|---|---|
| FY2025 actual vs budget | $4.42M vs $4.09M, **$333K (8.1%) over** |
| Usage vs rate | $324K usage-driven, $9K rate-driven |
| Biggest driver | AI/ML: $134K, 40% of the overspend |
| Forecast error, Jul-Dec 2025 holdout | Driver-based **2.6% MAPE**; last month flat 9.1%; 3-month run rate 12.9% |
| FY2026 forecast | $4.92M base ($4.57M low, $5.33M high) |
| December accrual from 25 days | 0.2% from the final invoice |

## Method
- **Variance:** usage = (actual usage - budget usage) x budget rate; rate = (actual rate - budget rate) x actual usage.
- **Forecast:** transactions x cost per transaction, with year-on-year growth and the 2024 holiday uplift. Only data up to June 2025 is used.
- **Scenarios:** editable assumption cells in Excel (growth, unit cost drift, commitment discount).
- **Accrual:** 25 billed days scaled to 31.

## Limits
- The first driver forecast had no holiday uplift and did worse (12.4% MAPE) than "last month flat". The uplift was added after seeing that result, so the holdout is not fully blind.
- The holiday peak is built into the data, which flatters the driver method.
- Daily December usage is simulated evenly, so the accrual accuracy is optimistic.
- The commitment discount (20% on 40% of spend) is an assumption, not a vendor price.

## Files
- `output/cloud_fpa_model.xlsx`: Excel model (SUMIFS / SUMPRODUCT variance, scenario inputs, backtest, accrual)
- `output/cloud_fpa_executive_review.pptx`: 4-slide leadership summary
- `data/cloud_spend_monthly.csv`
- `build.py`: regenerates everything (`pip install pandas numpy openpyxl python-pptx`, then `python build.py`)
