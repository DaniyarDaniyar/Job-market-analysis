-- Share, not raw count: roles differ greatly in how many postings publish a salary.
WITH averages AS (
 SELECT role_id, AVG(salary_usd) AS role_mean, COUNT(salary_usd) AS salary_known
 FROM jobs GROUP BY role_id
)
SELECT r.name AS role, a.salary_known, a.role_mean AS role_mean_salary_usd,
 COUNT(*) AS above_average_jobs,
 100.0*COUNT(*)/a.salary_known AS above_average_pct
FROM jobs j JOIN roles r USING(role_id) JOIN averages a USING(role_id)
WHERE j.salary_usd>a.role_mean
GROUP BY r.role_id ORDER BY above_average_pct DESC;
