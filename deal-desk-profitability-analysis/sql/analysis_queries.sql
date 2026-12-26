-- name: deal_economics
-- One view holds the margin logic so every query uses the same definitions.
-- Assumes a 9% annual cost of capital.
DROP VIEW IF EXISTS deal_economics;
CREATE VIEW deal_economics AS
WITH base AS (
    SELECT d.*, c.segment, c.first_year,
           list_value * (1 - discount_pct) AS net_revenue
    FROM deals d JOIN customers c USING (customer_id)
), layers AS (
    SELECT *,
           net_revenue - product_cost AS gross_margin,
           vendor_rebate + backend_funding * backend_probability AS partner_funding,
           net_revenue * 0.09 * expected_days_to_pay / 365.0 AS financing_cost,
           net_revenue * default_probability AS expected_bad_debt
    FROM base
)
SELECT *,
       gross_margin + partner_funding - cost_to_serve - financing_cost - expected_bad_debt
           AS contribution
FROM layers;

-- name: margin_waterfall
SELECT ROUND(SUM(list_value))                  AS list_value,
       ROUND(SUM(list_value - net_revenue))    AS discount,
       ROUND(SUM(net_revenue))                 AS net_revenue,
       ROUND(SUM(product_cost))                AS product_cost,
       ROUND(SUM(gross_margin))                AS gross_margin,
       ROUND(SUM(partner_funding))             AS partner_funding,
       ROUND(SUM(cost_to_serve))               AS cost_to_serve,
       ROUND(SUM(financing_cost))              AS financing_cost,
       ROUND(SUM(expected_bad_debt))           AS expected_bad_debt,
       ROUND(SUM(contribution))                AS contribution
FROM deal_economics WHERE outcome = 'Won';

-- name: segment_category
SELECT segment, category, COUNT(*) AS won_deals,
       ROUND(SUM(net_revenue)) AS net_revenue,
       ROUND(100.0 * SUM(gross_margin) / SUM(net_revenue), 1) AS gross_margin_pct,
       ROUND(100.0 * SUM(contribution) / SUM(net_revenue), 1) AS contribution_pct
FROM deal_economics WHERE outcome = 'Won'
GROUP BY segment, category
ORDER BY contribution_pct;

-- name: discount_bands
-- Expected contribution per quote = win rate x average contribution if won.
SELECT CASE WHEN discount_pct < 0.06 THEN '1: 0-6%'
            WHEN discount_pct < 0.10 THEN '2: 6-10%'
            WHEN discount_pct < 0.14 THEN '3: 10-14%'
            WHEN discount_pct < 0.18 THEN '4: 14-18%'
            ELSE '5: 18%+' END AS discount_band,
       COUNT(*) AS quotes,
       ROUND(100.0 * AVG(outcome = 'Won'), 1) AS win_rate_pct,
       ROUND(100.0 * SUM(contribution) / SUM(net_revenue), 1) AS contribution_pct,
       ROUND(AVG(outcome = 'Won') * AVG(contribution)) AS expected_contribution_per_quote
FROM deal_economics
GROUP BY discount_band ORDER BY discount_band;

-- name: win_loss_competitor
SELECT competitor, COUNT(*) AS quotes,
       ROUND(100.0 * AVG(outcome = 'Won'), 1) AS win_rate_pct,
       ROUND(100.0 * AVG(discount_pct), 1) AS avg_discount_pct
FROM deal_economics
GROUP BY competitor ORDER BY win_rate_pct DESC;

-- name: payment_terms
SELECT payment_terms_days, COUNT(*) AS won_deals,
       ROUND(AVG(expected_days_to_pay), 1) AS avg_days_to_pay,
       ROUND(100.0 * SUM(financing_cost) / SUM(net_revenue), 2) AS financing_cost_pct,
       ROUND(100.0 * SUM(contribution) / SUM(net_revenue), 1) AS contribution_pct
FROM deal_economics WHERE outcome = 'Won'
GROUP BY payment_terms_days ORDER BY payment_terms_days;

-- name: customer_cohorts
-- Contribution per customer by the year they joined and years since joining.
WITH sizes AS (
    SELECT first_year, COUNT(*) AS customers FROM customers GROUP BY first_year
)
SELECT e.first_year AS cohort,
       CAST(strftime('%Y', e.quote_date) AS INTEGER) - e.first_year + 1 AS year_number,
       s.customers,
       ROUND(SUM(e.contribution) / s.customers) AS contribution_per_customer
FROM deal_economics e JOIN sizes s USING (first_year)
WHERE e.outcome = 'Won'
GROUP BY cohort, year_number ORDER BY cohort, year_number;

-- name: guardrails
-- Approve at 8%+ contribution margin, escalate 4-8%, rework below 4%.
SELECT CASE WHEN contribution / net_revenue >= 0.08 THEN '1: Approve'
            WHEN contribution / net_revenue >= 0.04 THEN '2: Escalate'
            ELSE '3: Rework' END AS decision,
       COUNT(*) AS quotes,
       ROUND(SUM(net_revenue)) AS net_revenue,
       ROUND(SUM(contribution)) AS contribution,
       SUM(contribution - partner_funding < 0) AS loses_money_without_partner_funding
FROM deal_economics
GROUP BY decision ORDER BY decision;
