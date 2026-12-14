"""Stateless whole-VND allocation in fixed member-ID order (FR-21)."""


def calculate_shares(amount: int, participant_ids: list[str]) -> dict[str, int]:
    ids = sorted(set(participant_ids))
    if not ids:
        return {}
    base, remainder = divmod(amount, len(ids))
    return {member_id: base + (index < remainder) for index, member_id in enumerate(ids)}
