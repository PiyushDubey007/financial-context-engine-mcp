-- Financial Context Engine schema

CREATE TABLE IF NOT EXISTS accounts (
    id          INTEGER PRIMARY KEY,
    name        VARCHAR NOT NULL,
    type        VARCHAR NOT NULL,       -- checking, savings, brokerage, credit
    institution VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id          INTEGER PRIMARY KEY,
    account_id  INTEGER NOT NULL REFERENCES accounts(id),
    date        DATE NOT NULL,
    category    VARCHAR NOT NULL,       -- groceries, rent, subscriptions, etc.
    description VARCHAR,
    amount      DOUBLE NOT NULL         -- negative = debit, positive = credit
);

CREATE TABLE IF NOT EXISTS holdings (
    id             INTEGER PRIMARY KEY,
    symbol         VARCHAR NOT NULL,
    asset_class    VARCHAR NOT NULL,    -- equity, etf, crypto, bond
    quantity       DOUBLE NOT NULL,
    cost_basis     DOUBLE NOT NULL,     -- price per unit at purchase
    purchase_date  DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS api_call_log (
    id          INTEGER PRIMARY KEY,
    timestamp   TIMESTAMP NOT NULL,
    symbol      VARCHAR,
    provider    VARCHAR NOT NULL,
    allowed     BOOLEAN NOT NULL,        -- did the rate limiter allow this call?
    cached      BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE SEQUENCE IF NOT EXISTS seq_accounts START 1;
CREATE SEQUENCE IF NOT EXISTS seq_transactions START 1;
CREATE SEQUENCE IF NOT EXISTS seq_holdings START 1;
CREATE SEQUENCE IF NOT EXISTS seq_api_call_log START 1;
