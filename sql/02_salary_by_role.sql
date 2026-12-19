-- Median is the primary comparison: salaries are right-skewed, means are tail-sensitive.
WITH ranked AS (
 SELECT role_id, salary_usd,
  ROW_NUMBER() OVER(PARTITION BY role_id ORDER BY salary_usd) AS rn,
  COUNT(*) OVER(PARTITION BY role_id) AS n
 FROM jobs WHERE salary_usd IS NOT NULL
), medians AS (
 SELECT role_id, AVG(salary_usd) AS median_salary_usd FROM ranked
 WHERE rn IN ((n+1)/2,(n+2)/2) GROUP BY role_id
)
SELECT r.name AS role, COUNT(*) AS jobs, COUNT(j.salary_usd) AS salary_known,
 m.median_salary_usd, AVG(j.salary_usd) AS mean_salary_usd,
 MIN(j.salary_usd) AS min_salary_usd, MAX(j.salary_usd) AS max_salary_usd
FROM jobs j JOIN roles r USING(role_id) LEFT JOIN medians m USING(role_id)
GROUP BY r.role_id ORDER BY jobs DESC;
