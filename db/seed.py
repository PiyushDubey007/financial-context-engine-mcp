"""Populate the local DuckDB with ~6 months of synthetic transactions and a
small holdings set, so the project is demo-able without any real financial
data. Run with: python -m db.seed
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from db.store import LedgerStore

CATEGORIES = [
    "groceries", "rent", "subscriptions", "dining", "transport",
    "utilities", "entertainment", "salary", "freelance", "shopping",
]

HOLDINGS = [
    ("VTI", "etf", 12.0, 220.0),
    ("VOO", "etf", 8.0, 410.0),
    ("AAPL", "equity", 15.0, 175.0),
    ("MSFT", "equity", 6.0, 340.0),
    ("BTC-USD", "crypto", 0.05, 42000.0),
    ("ETH-USD", "crypto", 0.8, 2200.0),
    ("BND", "bond", 20.0, 72.0),
]


def seed(reset: bool = False) -> None:
    store = LedgerStore()

    checking = store.add_account("Primary Checking", "checking", "Local Bank")
    brokerage = store.add_account("Brokerage", "brokerage", "Local Broker")

    today = date.today()
    random.seed(42)  # reproducible demo data

    # ~6 months of transactions
    for days_ago in range(0, 182):
        d = today - timedelta(days=days_ago)
        # a couple of transactions most days, sparser on some
        n = random.choice([0, 0, 1, 1, 2])
        for _ in range(n):
            category = random.choice(CATEGORIES)
            if category == "salary":
                amount = round(random.uniform(2500, 3200), 2)
            elif category == "freelance":
                amount = round(random.uniform(100, 600), 2)
            elif category == "rent":
                amount = -round(random.uniform(900, 1200), 2)
            else:
                amount = -round(random.uniform(8, 180), 2)
            store.add_transaction(
                account_id=checking.id,
                date_=d,
                category=category,
                amount=amount,
                description=f"{category} txn",
            )

    for symbol, asset_class, qty, cost in HOLDINGS:
        purchase_date = today - timedelta(days=random.randint(60, 500))
        store.add_holding(symbol, asset_class, qty, cost, purchase_date)

    store.close()
    print("Seed complete: 2 accounts, ~150-200 transactions, "
          f"{len(HOLDINGS)} holdings.")


if __name__ == "__main__":
    seed()
