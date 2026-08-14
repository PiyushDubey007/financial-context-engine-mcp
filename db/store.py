"""LedgerStore: the only module allowed to touch DuckDB directly.

Everything else in the app (MCP tools, analytics) talks to this class, never
to raw SQL. That keeps the "ground truth" data layer deterministic and
testable in isolation from the LLM-facing parts of the system.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timezone
from pathlib import Path

import duckdb

from db.models import Account, Holding, NetWorthSummary, Transaction

SCHEMA_PATH = Path(__file__).parent / "schema.sql"


class LedgerStore:
    def __init__(self, db_path: str | None = None):
        self.db_path = db_path or os.getenv("DUCKDB_PATH", "./data/finance.duckdb")
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.con = duckdb.connect(self.db_path)
        self._init_schema()

    def _init_schema(self) -> None:
        self.con.execute(SCHEMA_PATH.read_text())

    # ---------- accounts ----------

    def add_account(self, name: str, type_: str, institution: str) -> Account:
        row = self.con.execute(
            "INSERT INTO accounts (id, name, type, institution) "
            "VALUES (nextval('seq_accounts'), ?, ?, ?) RETURNING *",
            [name, type_, institution],
        ).fetchone()
        return Account(id=row[0], name=row[1], type=row[2], institution=row[3])

    # ---------- transactions ----------

    def add_transaction(
        self, account_id: int, date_: date, category: str, amount: float, description: str = ""
    ) -> Transaction:
        row = self.con.execute(
            "INSERT INTO transactions (id, account_id, date, category, description, amount) "
            "VALUES (nextval('seq_transactions'), ?, ?, ?, ?, ?) RETURNING *",
            [account_id, date_, category, description, amount],
        ).fetchone()
        return Transaction(
            id=row[0], account_id=row[1], date=row[2], category=row[3],
            description=row[4], amount=row[5],
        )

    def get_recent_transactions(self, days: int = 30) -> list[Transaction]:
        rows = self.con.execute(
            "SELECT id, account_id, date, category, description, amount "
            "FROM transactions WHERE date >= current_date - INTERVAL (?) DAY "
            "ORDER BY date DESC",
            [days],
        ).fetchall()
        return [
            Transaction(id=r[0], account_id=r[1], date=r[2], category=r[3], description=r[4], amount=r[5])
            for r in rows
        ]

    def query_by_category(
        self, category: str, start_date: date | None = None, min_amount: float | None = None
    ) -> list[Transaction]:
        clauses = ["category = ?"]
        params: list = [category]
        if start_date is not None:
            clauses.append("date >= ?")
            params.append(start_date)
        if min_amount is not None:
            clauses.append("ABS(amount) >= ?")
            params.append(min_amount)
        where = " AND ".join(clauses)
        rows = self.con.execute(
            f"SELECT id, account_id, date, category, description, amount "
            f"FROM transactions WHERE {where} ORDER BY date DESC",
            params,
        ).fetchall()
        return [
            Transaction(id=r[0], account_id=r[1], date=r[2], category=r[3], description=r[4], amount=r[5])
            for r in rows
        ]

    # ---------- holdings ----------

    def add_holding(
        self, symbol: str, asset_class: str, quantity: float, cost_basis: float, purchase_date: date
    ) -> Holding:
        row = self.con.execute(
            "INSERT INTO holdings (id, symbol, asset_class, quantity, cost_basis, purchase_date) "
            "VALUES (nextval('seq_holdings'), ?, ?, ?, ?, ?) RETURNING *",
            [symbol, asset_class, quantity, cost_basis, purchase_date],
        ).fetchone()
        return Holding(
            id=row[0], symbol=row[1], asset_class=row[2], quantity=row[3],
            cost_basis=row[4], purchase_date=row[5],
        )

    def get_holdings(self) -> list[Holding]:
        rows = self.con.execute(
            "SELECT id, symbol, asset_class, quantity, cost_basis, purchase_date FROM holdings"
        ).fetchall()
        return [
            Holding(id=r[0], symbol=r[1], asset_class=r[2], quantity=r[3], cost_basis=r[4], purchase_date=r[5])
            for r in rows
        ]

    # ---------- aggregates ----------

    def net_worth_summary(self) -> NetWorthSummary:
        cash_row = self.con.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM transactions"
        ).fetchone()
        total_cash = cash_row[0] or 0.0

        holdings = self.get_holdings()
        total_invested = sum(h.cost_total for h in holdings)

        breakdown_rows = self.con.execute(
            "SELECT a.name, COALESCE(SUM(t.amount), 0) "
            "FROM accounts a LEFT JOIN transactions t ON t.account_id = a.id "
            "GROUP BY a.name"
        ).fetchall()
        breakdown = {r[0]: r[1] for r in breakdown_rows}

        return NetWorthSummary(
            total_cash=total_cash,
            total_invested=total_invested,
            net_worth=total_cash + total_invested,
            account_breakdown=breakdown,
        )

    # ---------- api call logging (used by the rate limiter in Phase 2) ----------

    def log_api_call(self, symbol: str, provider: str, allowed: bool, cached: bool = False) -> None:
        self.con.execute(
            "INSERT INTO api_call_log (id, timestamp, symbol, provider, allowed, cached) "
            "VALUES (nextval('seq_api_call_log'), ?, ?, ?, ?, ?)",
            [datetime.now(timezone.utc), symbol, provider, allowed, cached],
        )

    def close(self) -> None:
        self.con.close()
