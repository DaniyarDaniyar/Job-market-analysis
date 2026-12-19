-- Ordered by median; a skill's salary reflects role mix and posting selection, not skill value.
WITH s AS (
 SELECT js.skill_id, j.salary_usd FROM jobs j JOIN job_skills js USING(job_id)
 WHERE j.salary_usd IS NOT NULL
), ranked AS (
 SELECT skill_id, salary_usd,
  ROW_NUMBER() OVER(PARTITION BY skill_id ORDER BY salary_usd) AS rn,
  COUNT(*) OVER(PARTITION BY skill_id) AS n
 FROM s
), medians AS (
 SELECT skill_id, AVG(salary_usd) AS median_salary_usd FROM ranked
 WHERE rn IN ((n+1)/2,(n+2)/2) GROUP BY skill_id
)
SELECT k.name AS skill, COUNT(*) AS salary_known, m.median_salary_usd, AVG(s.salary_usd) AS mean_salary_usd
FROM s JOIN skills k USING(skill_id) JOIN medians m USING(skill_id)
GROUP BY s.skill_id HAVING COUNT(*)>=10 ORDER BY median_salary_usd DESC, skill;
