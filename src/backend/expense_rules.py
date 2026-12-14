"""Rules that apply to the complete state of a shared expense."""


class PayerOnlyExpenseError(Exception):
    """The expense must include at least one participant other than the payer."""


def require_non_payer(paid_by: str, participant_ids: list[str]) -> None:
    if not any(member_id != paid_by for member_id in participant_ids):
        raise PayerOnlyExpenseError
