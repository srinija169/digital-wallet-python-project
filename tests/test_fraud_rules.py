from app.money import fraud_decision


class FakeConnection:
    def __init__(self, rows):
        self.rows = rows
        self.query = None
        self.params = None

    def execute(self, query, params):
        self.query = query
        self.params = params
        return self

    def fetchall(self):
        return self.rows


def test_fraud_decision_uses_most_restrictive_matching_action():
    # These rows are in the order guaranteed by the production SQL ORDER BY.
    conn = FakeConnection([
        ("hard_limit", 1000, "REJECT"),
        ("review_threshold", 5000, "HOLD"),
        ("large_transfer", 100, "FLAG"),
    ])
    assert fraud_decision(conn, 10000) == ("hard_limit", "REJECT")
    assert conn.params == (10000,)
    assert "ORDER BY CASE action" in conn.query


def test_fraud_decision_returns_none_when_no_rule_matches():
    conn = FakeConnection([])
    assert fraud_decision(conn, 100) == (None, None)
