SELECT COUNT(*) AS transactions,
       ROUND(100.0 * SUM(status = 'auto_approved') / COUNT(*), 2) AS auto_approval_percent
FROM expense;
