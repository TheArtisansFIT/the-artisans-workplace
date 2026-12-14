from backend.split_calculator import calculate_shares


def test_split_is_order_independent_and_uses_unique_ids():
    shares = calculate_shares(5, ["usr_c", "usr_b", "usr_a", "usr_b"])
    assert shares == {"usr_a": 2, "usr_b": 2, "usr_c": 1}
    assert shares == calculate_shares(5, ["usr_a", "usr_b", "usr_c"])
    assert sum(shares.values()) == 5
