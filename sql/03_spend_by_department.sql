SELECT emp.department, ROUND(SUM(e.amount), 2) AS spend
FROM expense e
JOIN employee emp ON emp.employee_id = e.employee_id
GROUP BY emp.department
ORDER BY spend DESC;
