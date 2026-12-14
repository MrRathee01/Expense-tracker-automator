from datetime import datetime

from sqlalchemy import create_engine, text


class ReviewService:
    def __init__(self, db_path: str = "expense_tracker.sqlite") -> None:
        self.engine = create_engine(f"sqlite:///{db_path}")

    def approve(self, expense_id: int, reviewer: str, comment: str = "") -> None:
        self._save(expense_id, reviewer, comment, "approved", None)

    def change(self, expense_id: int, reviewer: str, category_id: int, comment: str = "") -> None:
        self._save(expense_id, reviewer, comment, "approved", category_id)

    def reject(self, expense_id: int, reviewer: str, comment: str = "") -> None:
        self._save(expense_id, reviewer, comment, "rejected", None)

    def _save(
        self,
        expense_id: int,
        reviewer: str,
        comment: str,
        decision: str,
        category_id: int | None,
    ) -> None:
        reviewer = reviewer.strip() or "Unknown reviewer"
        with self.engine.begin() as connection:
            if category_id is not None:
                connection.execute(
                    text(
                        "UPDATE prediction SET category_id = :category_id "
                        "WHERE expense_id = :expense_id"
                    ),
                    {"category_id": category_id, "expense_id": expense_id},
                )

            connection.execute(
                text(
                    "INSERT INTO review "
                    "(expense_id, final_category_id, reviewer, reviewed_at, comment, decision) "
                    "VALUES (:expense_id, :category_id, :reviewer, :reviewed_at, :comment, :decision)"
                ),
                {
                    "expense_id": expense_id,
                    "category_id": category_id,
                    "reviewer": reviewer,
                    "reviewed_at": datetime.now().isoformat(timespec="seconds"),
                    "comment": comment,
                    "decision": decision,
                },
            )
            status = "rejected" if decision == "rejected" else "approved"
            connection.execute(
                text("UPDATE expense SET status = :status WHERE expense_id = :expense_id"),
                {"status": status, "expense_id": expense_id},
            )
            connection.execute(
                text("UPDATE anomaly SET resolved = 1 WHERE expense_id = :expense_id"),
                {"expense_id": expense_id},
            )
