"""Backfill stored allocations without changing expenses or repayment records."""

import argparse
import os
from functools import partial

from dotenv import load_dotenv
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from .collection import EXPENSE_AMOUNT_MAX
from .connection import connect_database
from .expense_shares import expense_share_document


def _valid_id(value):
    return isinstance(value, str) and bool(value)


def _valid_amount(value, minimum):
    return isinstance(value, int) and not isinstance(value, bool) and minimum <= value <= EXPENSE_AMOUNT_MAX


def legacy_share_amounts(expense, obligations):
    payer = expense.get("creditor_id", expense.get("paid_by"))
    participants = expense.get("participant_ids")
    total = expense.get("total_amount", expense.get("amount"))
    if not _valid_id(expense["_id"]) or not _valid_id(payer) or not _valid_amount(total, 1):
        raise ValueError("invalid expense ID, payer, or total")
    if (not isinstance(participants, list) or not all(map(_valid_id, participants))
            or len(participants) != len(set(participants))):
        raise ValueError("invalid or duplicate participant IDs")
    expected = set(participants) - {payer}
    if not expected:
        raise ValueError("missing non-payer participant")

    amounts = {}
    for obligation in obligations:
        debtor = obligation.get("debtor_id")
        amount = obligation.get("share_amount", obligation.get("amount"))
        if (not _valid_id(debtor) or debtor not in expected or debtor in amounts
                or obligation.get("creditor_id") != payer or not _valid_amount(amount, 0)):
            raise ValueError("unexpected or invalid repayment obligation")
        amounts[debtor] = amount
    if set(amounts) != expected:
        raise ValueError("missing repayment obligation")

    residual = total - sum(amounts.values())
    if residual < 0 or (payer not in participants and residual != 0):
        raise ValueError("obligation amounts do not reconcile with the expense total")
    if payer in participants:
        amounts[payer] = residual
    return amounts


def _missing_shares(db, expense, session):
    expense_id = expense["_id"]
    criteria = {"expense_id": expense_id}
    with db.repayment_obligations.find(criteria, session=session) as rows:
        expected = legacy_share_amounts(expense, rows)
    seen = set()
    with db.expense_shares.find(criteria, session=session) as rows:
        for share in rows:
            participant = share.get("participant_id")
            amount = share.get("share_amount")
            if (not _valid_id(participant) or participant in seen or participant not in expected
                    or not _valid_amount(amount, 0) or amount != expected[participant]):
                raise ValueError("existing share disagrees with historical allocation")
            seen.add(participant)
    return [expense_share_document(expense_id, participant, expected[participant])
            for participant in sorted(expected.keys() - seen)]


def migrate(db, *, apply=False):
    """Preflight the entire collection before writing. Run with writers paused."""
    missing = 0
    errors = []
    with db.expenses.find({}) as expenses:
        for expense in expenses:
            try:
                missing += len(_missing_shares(db, expense, None))
            except ValueError as exc:
                errors.append(f"{expense['_id']}: {exc}")

    if errors or not apply or not missing:
        return missing, errors

    keys = [("expense_id", 1), ("participant_id", 1)]
    if not any(spec.get("key") == keys and spec.get("unique") and not spec.get("partialFilterExpression")
               for spec in db.expense_shares.index_information().values()):
        raise RuntimeError("Initialize the expense_shares unique index before applying the migration.")

    def write(expense_id, session):
        expense = db.expenses.find_one({"_id": expense_id}, session=session)
        if expense is None:
            raise RuntimeError("An expense disappeared during backfill. Pause writers before retrying.")
        rows = _missing_shares(db, expense, session)
        if rows:
            db.expense_shares.insert_many(rows, session=session)
        return len(rows)

    inserted = 0
    with db.expenses.find({}, {"_id": 1}) as expenses, db.client.start_session() as session:
        for expense in expenses:
            inserted += session.with_transaction(
                partial(write, expense["_id"]),
                read_concern=ReadConcern("snapshot"), write_concern=WriteConcern("majority"),
            )
    return inserted, []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write missing rows. Pause expense writers first.")
    args = parser.parse_args()
    load_dotenv()
    uri = (os.getenv("MONGODB_URI") or os.getenv("MONGO_URI") or "").strip()
    if not uri:
        parser.error("Set MONGODB_URI or MONGO_URI.")
    db = connect_database(uri, os.getenv("MONGO_DB_NAME", "splitnest"))
    try:
        count, errors = migrate(db, apply=args.apply)
        if errors:
            for error in errors:
                print(error)
            return 1
        print(f"{'Inserted' if args.apply else 'Missing'} expense shares: {count}")
        return 0
    finally:
        db.client.close()


if __name__ == "__main__":
    raise SystemExit(main())
