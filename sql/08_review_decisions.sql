SELECT r.decision, r.reviewer, COUNT(*) AS decisions
FROM review r
GROUP BY r.decision, r.reviewer
ORDER BY decisions DESC;
