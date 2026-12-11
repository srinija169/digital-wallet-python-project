from app.money import body_hash


def test_body_hash_is_independent_of_dictionary_key_order():
    assert body_hash({"amount_paise": 100, "note": "x"}) == body_hash(
        {"note": "x", "amount_paise": 100}
    )


def test_body_hash_changes_when_amount_changes():
    assert body_hash({"amount_paise": 100}) != body_hash({"amount_paise": 101})


def test_body_hash_changes_when_note_changes():
    assert body_hash({"amount_paise": 100, "note": "a"}) != body_hash(
        {"amount_paise": 100, "note": "b"}
    )
