import os
import tempfile
from datetime import date, timedelta

import pytest

from db.store import LedgerStore


@pytest.fixture
def store():
    with tempfile.TemporaryDirectory() as tmp:
        db_path = os.path.join(tmp, "test.duckdb")
        s = LedgerStore(db_path=db_path)
        yield s
        s.close()


def test_add_and_query_account(store):
    acc = store.add_account("Checking", "checking", "Test Bank")
    assert acc.id is not None
    assert acc.name == "Checking"


def test_add_and_query_transactions(store):
    acc = store.add_account("Checking", "checking", "Test Bank")
    store.add_transaction(acc.id, date.today(), "groceries", -50.0, "Weekly shop")
    store.add_transaction(acc.id, date.today() - timedelta(days=40), "groceries", -30.0, "Old txn")

    recent = store.get_recent_transactions(days=30)
    assert len(recent) == 1
    assert recent[0].category == "groceries"
    assert recent[0].amount == -50.0


def test_query_by_category_filters(store):
    acc = store.add_account("Checking", "checking", "Test Bank")
    store.add_transaction(acc.id, date.today(), "dining", -15.0)
    store.add_transaction(acc.id, date.today(), "dining", -85.0)
    store.add_transaction(acc.id, date.today(), "rent", -1000.0)

    dining = store.query_by_category("dining")
    assert len(dining) == 2

    big_dining = store.query_by_category("dining", min_amount=50)
    assert len(big_dining) == 1
    assert big_dining[0].amount == -85.0


def test_add_and_query_holdings(store):
    h = store.add_holding("AAPL", "equity", 10.0, 150.0, date.today())
    assert h.cost_total == 1500.0

    holdings = store.get_holdings()
    assert len(holdings) == 1
    assert holdings[0].symbol == "AAPL"


def test_net_worth_summary(store):
    acc = store.add_account("Checking", "checking", "Test Bank")
    store.add_transaction(acc.id, date.today(), "salary", 3000.0)
    store.add_transaction(acc.id, date.today(), "rent", -1000.0)
    store.add_holding("VTI", "etf", 10.0, 200.0, date.today())

    summary = store.net_worth_summary()
    assert summary.total_cash == 2000.0
    assert summary.total_invested == 2000.0
    assert summary.net_worth == 4000.0


def test_api_call_logging(store):
    store.log_api_call("AAPL", "yfinance", allowed=True, cached=False)
    store.log_api_call("AAPL", "yfinance", allowed=False, cached=False)
    rows = store.con.execute("SELECT COUNT(*) FROM api_call_log").fetchone()
    assert rows[0] == 2
