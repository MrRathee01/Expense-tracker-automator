SELECT substr(txn_date, 1, 7) AS month,
       ROUND(SUM(amount), 2) AS spend
FROM expense
GROUP BY month
ORDER BY month;
