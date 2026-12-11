"""Safe LLM boundary. The mock returns structured intent; it never receives DB credentials or SQL access."""
from datetime import date

class StatementParser:
    def parse(self, question: str) -> dict:
        q = question.lower()
        if "largest" in q or "biggest" in q:
            kind = "largest"
        elif "how many" in q or "number of" in q or "count" in q:
            kind = "count"
        elif "received" in q or "got from" in q:
            kind = "received"
        else:
            kind = "sent"
        # Deliberately conservative date defaults; callers must specify dates for useful exact answers.
        return {"type":kind,"from":date.today().replace(day=1).isoformat(),"to":date.today().isoformat(),"counterparty":None}
