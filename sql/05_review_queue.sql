SELECT e.txn_id, e.txn_date, v.canonical_name AS vendor,
       e.amount, p.confidence, p.reason
FROM expense e
JOIN vendor v ON v.vendor_id = e.vendor_id
JOIN prediction p ON p.expense_id = e.expense_id
WHERE e.status = 'needs_review';
