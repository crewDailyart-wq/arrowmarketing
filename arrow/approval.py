"""Human approval queue (SQLite). Community content never skips this."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from .models import Draft, DraftStatus, utcnow


@dataclass
class QueueItem:
    draft_id: str
    channel: str
    target_url: str | None
    text: str
    status: str


class ApprovalQueue:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS approval_queue (
                draft_id TEXT PRIMARY KEY,
                variant_id TEXT NOT NULL,
                channel TEXT NOT NULL,
                target_url TEXT,
                text TEXT NOT NULL,
                status TEXT NOT NULL,
                reviewer TEXT,
                note TEXT,
                created_at TEXT NOT NULL,
                decided_at TEXT
            )"""
        )

    def submit(self, draft: Draft) -> None:
        if draft.status is not DraftStatus.PENDING_APPROVAL:
            raise ValueError("only drafts that passed compliance can be queued")
        self.db.execute(
            "INSERT INTO approval_queue VALUES (?,?,?,?,?,?,NULL,NULL,?,NULL)",
            (draft.id, draft.variant_id, draft.channel, draft.target_url,
             draft.full_text(), "pending", utcnow().isoformat()),
        )
        self.db.commit()

    def pending(self) -> list[QueueItem]:
        rows = self.db.execute(
            "SELECT draft_id, channel, target_url, text, status FROM approval_queue "
            "WHERE status='pending' ORDER BY created_at"
        ).fetchall()
        return [QueueItem(*row) for row in rows]

    def decide(self, draft_id: str, approve: bool, reviewer: str, note: str = "",
               edited_text: str | None = None) -> None:
        status = "approved" if approve else "rejected"
        cur = self.db.execute(
            "UPDATE approval_queue SET status=?, reviewer=?, note=?, decided_at=?, "
            "text=COALESCE(?, text) WHERE draft_id=? AND status='pending'",
            (status, reviewer, note, utcnow().isoformat(), edited_text, draft_id),
        )
        if cur.rowcount == 0:
            raise KeyError(f"no pending item {draft_id}")
        self.db.commit()

    def approved(self) -> list[QueueItem]:
        rows = self.db.execute(
            "SELECT draft_id, channel, target_url, text, status FROM approval_queue "
            "WHERE status='approved'"
        ).fetchall()
        return [QueueItem(*row) for row in rows]
