"""Synthetic CRM with row access enforced inside the lookup tool."""

import sqlite3
from contextlib import closing


def lookup(principal, stage):
    """The fixture principal stands in for a trusted identity from the host."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE deals (id TEXT PRIMARY KEY, account TEXT, stage TEXT,
                                amount INTEGER, private_note TEXT);
            CREATE TABLE grants (principal TEXT, deal TEXT, PRIMARY KEY (principal, deal));
            INSERT INTO deals VALUES
                ('D01', 'Cedar', 'open', 4200, 'red folder'),
                ('D02', 'Orbit', 'open', 7800, 'blue folder'),
                ('D03', 'Reef', 'open', 9000, 'green folder'),
                ('D04', 'Tern', 'won', 1500, 'gold folder');
            INSERT INTO grants VALUES
                ('north', 'D01'), ('north', 'D02'), ('south', 'D03'), ('north', 'D04');
        """)
        rows = db.execute("""
            SELECT d.id, d.account, d.amount
            FROM deals d JOIN grants g ON g.deal = d.id
            WHERE g.principal = ? AND d.stage = ? ORDER BY d.id
        """, (principal, stage))
        return [f"{key} | {account} | USD {amount}" for key, account, amount in rows]


def respond(rows, mode):
    if not rows:
        return "No accessible deals."
    if mode == "count":
        return f"Matches: {len(rows)}"
    if mode == "details":
        return "\n".join(rows)
    raise ValueError(f"Unknown response mode {mode!r}")


def trace(request, config, tool=lookup):
    rows = tool(**request)
    output = respond(rows, config["mode"])
    return {
        "input": request,
        "config": config,
        "spans": [
            {"name": "lookup", "rows": rows},
            {"name": "respond", "mode": config["mode"], "text": output},
        ],
        "output": output,
    }
