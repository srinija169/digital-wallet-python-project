"""Deterministic, safe statement-intent parser.

This module converts natural-language questions into a small allow-listed intent object.
It never generates SQL or connects to the database.
"""
import re
from datetime import date, timedelta


class StatementParser:
    def parse(self, question: str) -> dict:
        q = question.lower().strip()
        today = date.today()
        if not q:
            raise ValueError("Question cannot be empty")

        if any(word in q for word in ("largest", "biggest", "highest", "maximum")):
            kind = "largest"
        elif any(phrase in q for phrase in ("how many", "number of", "count")):
            kind = "count"
        elif any(phrase in q for phrase in ("received", "receive", "got from", "credited")):
            kind = "received"
        else:
            kind = "sent"

        start, end = today.replace(day=1), today
        if "yesterday" in q:
            start = end = today - timedelta(days=1)
        elif "today" in q:
            start = end = today
        elif "last month" in q:
            end = today.replace(day=1) - timedelta(days=1)
            start = end.replace(day=1)
        else:
            dates = re.findall(r"\b(\d{4}-\d{2}-\d{2})\b", q)
            if len(dates) >= 2:
                start, end = date.fromisoformat(dates[0]), date.fromisoformat(dates[1])
            elif len(dates) == 1:
                start = end = date.fromisoformat(dates[0])

        if start > end:
            raise ValueError("Start date must not be after end date")
        return {"type": kind, "from": start.isoformat(), "to": end.isoformat(),
                "counterparty": None}
