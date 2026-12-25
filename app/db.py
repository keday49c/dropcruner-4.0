"""Banco multi-tenant do DropCruner comercial (Fase 1: SQLite).

Contrato pensado para migrar para Postgres: toda tabela de cliente tem
user_id (tenant) e nenhuma consulta cruza tenants.
"""

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def db_path() -> str:
    return os.getenv(
        "DROPCRUNER_APP_DB", str(BASE_DIR / "data" / "dropcruner-app.db")
    )


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def conn():
    path = db_path()
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(path, timeout=5.0)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    # Concorrência sem travar a tela: WAL + espera ocupada de 5s.
    c.execute("PRAGMA busy_timeout=5000")
    if path != ":memory:":
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db():
    with conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT UNIQUE NOT NULL,
                name TEXT DEFAULT '',
                password_hash TEXT NOT NULL,
                plan TEXT NOT NULL DEFAULT 'free',
                plan_status TEXT NOT NULL DEFAULT 'active',
                is_admin INTEGER NOT NULL DEFAULT 0,
                lang TEXT NOT NULL DEFAULT 'pt',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS password_resets (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                used_at TEXT
            );
            CREATE TABLE IF NOT EXISTS stores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                platform TEXT NOT NULL DEFAULT 'shopify',
                domain TEXT NOT NULL,
                access_token_enc TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'connected',
                created_at TEXT NOT NULL,
                UNIQUE(user_id, platform, domain)
            );
            CREATE TABLE IF NOT EXISTS candidates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                name TEXT NOT NULL,
                keyword TEXT DEFAULT '',
                niche TEXT DEFAULT '',
                cost REAL NOT NULL DEFAULT 0,
                price REAL NOT NULL DEFAULT 0,
                pas_score REAL,
                tier TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'candidate',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS usage_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                kind TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 1,
                period TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                plan TEXT NOT NULL,
                provider TEXT NOT NULL,
                external_id TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS billing_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider TEXT NOT NULL,
                event_id TEXT NOT NULL,
                user_id INTEGER REFERENCES users(id),
                plan TEXT NOT NULL DEFAULT '',
                action TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT '',
                external_id TEXT NOT NULL DEFAULT '',
                amount_cents INTEGER,
                currency TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE(provider, event_id)
            );
            CREATE TABLE IF NOT EXISTS purchase_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                candidate_id INTEGER REFERENCES candidates(id),
                supplier TEXT NOT NULL DEFAULT 'cj',
                quantity INTEGER NOT NULL DEFAULT 1,
                unit_cost REAL NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'draft',
                external_id TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS brain_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                deployment TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ok',
                input_tokens INTEGER,
                output_tokens INTEGER,
                total_tokens INTEGER,
                estimated_cost REAL,
                currency TEXT NOT NULL DEFAULT 'USD',
                period TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS decision_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                candidate_id INTEGER REFERENCES candidates(id),
                product_name TEXT NOT NULL DEFAULT '',
                score REAL,
                verdict TEXT NOT NULL DEFAULT '',
                budget REAL,
                suggested_investment REAL,
                source TEXT NOT NULL DEFAULT 'formula',
                data_quality TEXT NOT NULL DEFAULT 'estimado',
                assumptions_json TEXT NOT NULL DEFAULT '{}',
                economics_json TEXT NOT NULL DEFAULT '{}',
                simulation_json TEXT NOT NULL DEFAULT '{}',
                engine_version TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS money_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id),
                kind TEXT NOT NULL,
                amount REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'USD',
                description TEXT DEFAULT '',
                external_ref TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE(user_id, external_ref)
            );
            """
        )
        # Colunas aditivas do pedido ao fornecedor (bancos antigos da
        # Fase 1 ganham as colunas sem perder dados).
        cols = {r[1] for r in c.execute("PRAGMA table_info(purchase_orders)")}
        extra = {
            "variant_id": "TEXT DEFAULT ''", "sku": "TEXT DEFAULT ''",
            "customer_name": "TEXT DEFAULT ''",
            "customer_email": "TEXT DEFAULT ''", "phone": "TEXT DEFAULT ''",
            "country_code": "TEXT DEFAULT ''", "country": "TEXT DEFAULT ''",
            "province": "TEXT DEFAULT ''", "city": "TEXT DEFAULT ''",
            "address": "TEXT DEFAULT ''", "address2": "TEXT DEFAULT ''",
            "zip": "TEXT DEFAULT ''", "logistic_name": "TEXT DEFAULT ''",
            "from_country_code": "TEXT DEFAULT 'CN'",
            "estimated_cost": "REAL", "actual_cost": "REAL",
            "currency": "TEXT DEFAULT 'USD'",
            "cj_status": "TEXT DEFAULT ''",
            "tracking_number": "TEXT DEFAULT ''",
            "tracking_url": "TEXT DEFAULT ''",
            "error_message": "TEXT DEFAULT ''",
            "attempts": "INTEGER NOT NULL DEFAULT 0",
            "sent_at": "TEXT",
        }
        for name, ddl in extra.items():
            if name not in cols:
                c.execute(f"ALTER TABLE purchase_orders ADD COLUMN {name} {ddl}")
        # Colunas aditivas da decisão GPT-6.3 (fonte da nota honesta:
        # 'formula' x 'gpt63', investimento sugerido, motivo, riscos).
        cand_cols = {r[1] for r in c.execute("PRAGMA table_info(candidates)")}
        cand_extra = {
            "score_source": "TEXT NOT NULL DEFAULT 'formula'",
            "suggested_investment": "REAL",
            "decision_reason": "TEXT DEFAULT ''",
            "decision_risks": "TEXT DEFAULT ''",
            # Origem/qualidade dos dados da análise (estimado,
            # informado, observado ou ausente) visível na tela.
            "data_source": "TEXT NOT NULL DEFAULT 'estimate'",
        }
        for name, ddl in cand_extra.items():
            if name not in cand_cols:
                c.execute(f"ALTER TABLE candidates ADD COLUMN {name} {ddl}")
        # Venda/custo ligado ao produto (passo 4: vigia e avisa).
        mv_cols = {r[1] for r in c.execute(
            "PRAGMA table_info(money_movements)")}
        if "candidate_id" not in mv_cols:
            c.execute("ALTER TABLE money_movements ADD COLUMN "
                      "candidate_id INTEGER REFERENCES candidates(id)")


def current_period() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def usage_count(user_id: int, kind: str) -> int:
    with conn() as c:
        row = c.execute(
            "SELECT COALESCE(SUM(quantity),0) AS n FROM usage_ledger"
            " WHERE user_id=? AND kind=? AND period=?",
            (user_id, kind, current_period()),
        ).fetchone()
        return int(row["n"])


def record_usage(user_id: int, kind: str, quantity: int = 1):
    with conn() as c:
        c.execute(
            "INSERT INTO usage_ledger (user_id, kind, quantity, period, created_at)"
            " VALUES (?,?,?,?,?)",
            (user_id, kind, quantity, current_period(), now_iso()),
        )


def record_brain_call(user_id: int, deployment: str, status: str,
                      usage: dict | None = None,
                      estimated_cost: float | None = None,
                      currency: str = "USD"):
    """Ledger do cérebro GPT-6.3: 1 chamada = 1 de quota do plano
    (usage_ledger kind='brain_call') + detalhe de tokens/custo
    estimado quando a API devolve usage. Sem preço configurado,
    estimated_cost fica NULL — custo nunca é inventado."""
    usage = usage or {}
    record_usage(user_id, "brain_call")
    with conn() as c:
        c.execute(
            "INSERT INTO brain_ledger (user_id, deployment, status,"
            " input_tokens, output_tokens, total_tokens,"
            " estimated_cost, currency, period, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (user_id, deployment, status, usage.get("input_tokens"),
             usage.get("output_tokens"), usage.get("total_tokens"),
             estimated_cost, currency, current_period(), now_iso()),
        )


def record_decision(user_id, candidate_id, product_name, score, verdict,
                    budget, suggested, source, data_quality,
                    assumptions, economics, simulation,
                    engine_version):
    """Snapshot imutável de cada análise (decision ledger): premissas,
    nota, veredito, orçamento, fonte e versão do motor na época.
    Histórico do dashboard lê daqui; nunca é reescrito."""
    import json as _json
    with conn() as c:
        cur = c.execute(
            "INSERT INTO decision_ledger (user_id, candidate_id,"
            " product_name, score, verdict, budget,"
            " suggested_investment, source, data_quality,"
            " assumptions_json, economics_json, simulation_json,"
            " engine_version, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (user_id, candidate_id, product_name, score, verdict,
             budget, suggested, source, data_quality,
             _json.dumps(assumptions, ensure_ascii=False, default=str),
             _json.dumps(economics, ensure_ascii=False, default=str),
             _json.dumps(simulation, ensure_ascii=False, default=str),
             engine_version, now_iso()))
        return cur.lastrowid
