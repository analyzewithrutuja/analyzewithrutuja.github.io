-- Portfolio KPIs
SELECT COUNT(*) AS projects, ROUND(SUM(approved_budget)/1e6,1) AS budget_m,
       ROUND(SUM(approved_changes)/1e6,2) AS approved_changes_m,
       ROUND(SUM(pending_changes)/1e6,2) AS pending_changes_m,
       ROUND(100.0*SUM(approved_changes)/SUM(approved_budget),1) AS change_order_pct
FROM fact_cost;

-- Average slip by phase
SELECT phase, ROUND(AVG(slip_days),1) AS avg_slip_days, SUM(overdue) AS overdue
FROM fact_milestone GROUP BY phase, phase_order ORDER BY phase_order;

-- Contractor scorecard at handover
WITH h AS (
  SELECT d.contractor_key, f.slip_days
  FROM fact_milestone f JOIN dim_project d USING (project_id)
  WHERE f.phase = 'Handover' AND f.actual_date IS NOT NULL)
SELECT c.contractor_name, COUNT(*) AS completed,
       ROUND(100.0*AVG(slip_days <= 30),1) AS within_30_days_pct,
       RANK() OVER (ORDER BY AVG(slip_days <= 30) DESC) AS rnk
FROM h JOIN dim_contractor c USING (contractor_key) GROUP BY c.contractor_name;

-- Change-order value by reason
SELECT reason, ROUND(SUM(amount)/1e3,0) AS approved_k
FROM fact_change_order WHERE status='Approved' GROUP BY reason ORDER BY approved_k DESC;
