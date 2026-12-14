SELECT v.canonical_name AS vendor, COUNT(*) AS transactions,
       ROUND(SUM(e.amount), 2) AS spend
FROM expense e
JOIN vendor v ON v.vendor_id = e.vendor_id
GROUP BY v.canonical_name
ORDER BY spend DESC
LIMIT 10;
