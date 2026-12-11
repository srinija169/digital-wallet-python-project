from app.money import body_hash

def test_body_hash_is_order_independent():
    assert body_hash({"amount_paise":100,"note":"x"}) == body_hash({"note":"x","amount_paise":100})

def test_body_hash_changes_with_amount():
    assert body_hash({"amount_paise":100}) != body_hash({"amount_paise":101})
