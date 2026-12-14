import pytest

from database.migrate_expense_shares import legacy_share_amounts


EXPENSE = {
    "_id": "exp_legacy", "total_amount": 3, "locked": True,
    "creditor_id": "usr_a", "participant_ids": ["usr_a", "usr_z"],
}
OBLIGATION = {"debtor_id": "usr_z", "creditor_id": "usr_a", "share_amount": 2}


def test_legacy_share_backfill_preserves_recorded_amounts_over_current_split_order():
    assert legacy_share_amounts(EXPENSE, [OBLIGATION]) == {"usr_z": 2, "usr_a": 1}
    assert legacy_share_amounts(dict(EXPENSE, participant_ids=["usr_z"], total_amount=2),
                                [OBLIGATION]) == {"usr_z": 2}


@pytest.mark.parametrize("expense,obligations", [
    (EXPENSE, []),
    (EXPENSE, [OBLIGATION, OBLIGATION]),
    (EXPENSE, [dict(OBLIGATION, debtor_id="usr_a")]),
    (EXPENSE, [dict(OBLIGATION, share_amount=4)]),
    (dict(EXPENSE, participant_ids=["usr_z"]), [OBLIGATION]),
    (dict(EXPENSE, total_amount=1_000_000_001), [OBLIGATION]),
])
def test_inconsistent_legacy_allocation_requires_manual_review(expense, obligations):
    with pytest.raises(ValueError):
        legacy_share_amounts(expense, obligations)
