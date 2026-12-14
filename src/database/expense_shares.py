"""Shared MongoDB representation for expense shares and their backfill."""

from bson.int64 import Int64


def expense_share_document(expense_id: str, participant_id: str, amount: int) -> dict:
    return {
        "_id": f"share_{len(expense_id)}_{expense_id}_{participant_id}",
        "expense_id": expense_id,
        "participant_id": participant_id,
        "share_amount": Int64(amount),
    }
