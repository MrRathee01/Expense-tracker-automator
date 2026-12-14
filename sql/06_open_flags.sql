SELECT e.txn_id, a.rule_code, a.severity
FROM expense e
JOIN anomaly a ON a.expense_id = e.expense_id
WHERE a.resolved = 0
ORDER BY a.severity DESC;
