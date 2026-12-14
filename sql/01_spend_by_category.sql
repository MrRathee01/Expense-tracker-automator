SELECT c.name AS category, ROUND(SUM(e.amount), 2) AS spend
FROM expense e
JOIN prediction p ON p.expense_id = e.expense_id
JOIN category c ON c.category_id = p.category_id
GROUP BY c.name
ORDER BY spend DESC;
