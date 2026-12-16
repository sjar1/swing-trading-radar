"""Durable Bot 1 PAPER time-exit intents. No broker transport."""
from dataclasses import dataclass
from datetime import date
import hashlib
import re


@dataclass(frozen=True)
class Intent:
    client_id: str
    quantity: int
    claimed: bool


class ExitJournal:
    def __init__(self, connect):
        self.connect = connect

    def claim(self, session, symbol, action, quantity):
        if (type(session) is not date or not re.fullmatch(r"[A-Z][A-Z.]{0,7}", symbol)
                or action not in {"cancel_exits", "close", "restore_protection"}
                or type(quantity) is not int or quantity <= 0):
            raise ValueError("Invalid Bot 1 exit intent")
        key = f"{session.isoformat()}/{symbol}/{action}"
        client_id = "bot1-age-" + hashlib.sha256(key.encode()).hexdigest()[:24]
        with self.connect() as db, db.cursor() as cursor:
            cursor.execute("""
                INSERT INTO bot1_paper_exit.intent
                    (session, symbol, action, client_id, quantity)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                RETURNING client_id
            """, (session, symbol, action, client_id, quantity))
            claimed = cursor.fetchone() is not None
            cursor.execute("""
                SELECT client_id, quantity FROM bot1_paper_exit.intent
                WHERE session = %s AND symbol = %s AND action = %s
            """, (session, symbol, action))
            saved = cursor.fetchone()
            if saved is None or saved[0] != client_id:
                raise RuntimeError("Bot 1 exit journal identity conflict")
        return Intent(saved[0], saved[1], claimed)
