"""
DropCruner 4.0 - Persistência (SQLite)

Antes desta camada, tesouraria e portfólio viviam só na RAM e zeravam a
cada reinício (P&L sempre zerado). Este módulo guarda transações, pedidos
e alertas em SQLite local. É a base mínima; no produto comercial
multi-tenant, o mesmo contrato migra para Postgres com tenant_id em
todas as tabelas (ver PLANO-COMERCIAL.md).
"""

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def default_db_path() -> str:
    return os.getenv(
        "DROPCRUNER_DB_PATH", str(BASE_DIR / "data" / "dropcruner.db")
    )


class Persistence:
    """Acesso SQLite simples e thread-safe o bastante para o processo único."""

    def __init__(self, db_path: str | None = None):
        self.db_path = db_path or default_db_path()
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self):
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transaction_id TEXT UNIQUE NOT NULL,
                    transaction_type TEXT NOT NULL,
                    amount REAL NOT NULL,
                    currency TEXT NOT NULL DEFAULT 'USD',
                    description TEXT DEFAULT '',
                    product_name TEXT,
                    store_id TEXT,
                    external_id TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    external_order_id TEXT UNIQUE NOT NULL,
                    total_price REAL NOT NULL DEFAULT 0,
                    currency TEXT DEFAULT 'USD',
                    status TEXT DEFAULT 'created',
                    raw_topic TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'info',
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    # ---- transações -------------------------------------------------
    def save_transaction(self, tx) -> None:
        with self._conn() as conn:
            conn.execute(
                """INSERT OR IGNORE INTO transactions
                   (transaction_id, transaction_type, amount, currency,
                    description, product_name, store_id, external_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    tx.transaction_id,
                    tx.transaction_type.value
                    if hasattr(tx.transaction_type, "value")
                    else str(tx.transaction_type),
                    tx.amount,
                    getattr(tx, "currency", "USD"),
                    tx.description or "",
                    tx.product_name,
                    tx.store_id,
                    tx.stripe_payment_id,
                    tx.timestamp.isoformat(),
                ),
            )

    def load_transactions(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM transactions ORDER BY id ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def next_transaction_number(self) -> int:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM transactions"
            ).fetchone()
            return int(row["n"]) + 1

    # ---- pedidos ----------------------------------------------------
    def upsert_order(
        self,
        external_order_id,
        total_price: float = 0.0,
        currency: str = "USD",
        status: str = "created",
        topic: str = "",
    ) -> None:
        now = datetime.utcnow().isoformat()
        with self._conn() as conn:
            conn.execute(
                """INSERT INTO orders
                   (external_order_id, total_price, currency, status,
                    raw_topic, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(external_order_id) DO UPDATE SET
                     status=excluded.status,
                     raw_topic=excluded.raw_topic,
                     updated_at=excluded.updated_at""",
                (
                    str(external_order_id),
                    float(total_price or 0),
                    currency or "USD",
                    status,
                    topic,
                    now,
                    now,
                ),
            )

    # ---- alertas ----------------------------------------------------
    def save_alert(self, event_type: str, message: str, severity: str = "info"):
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO alerts (event_type, severity, message, created_at)"
                " VALUES (?, ?, ?, ?)",
                (event_type, severity, message, datetime.utcnow().isoformat()),
            )

    def load_alerts(self, limit: int = 50) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]
