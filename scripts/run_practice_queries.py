#!/usr/bin/env python3
"""Run the practice SQL file and print a short result preview."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_URL = "postgresql+psycopg2://portfolio:portfolio_local@localhost:5432/telecom_portfolio"


def main() -> None:
    engine = create_engine(os.getenv("PORTFOLIO_DB_URL", DEFAULT_DB_URL))
    sql = (ROOT / "sql" / "practice_queries.sql").read_text()
    statements = [part.strip() for part in sql.split(";") if part.strip() and not part.strip().startswith("--")]
    # Keep comments attached by splitting on blank-line-separated statements more carefully.
    chunks = []
    current = []
    for line in sql.splitlines():
        current.append(line)
        if line.rstrip().endswith(";"):
            chunk = "\n".join(current).strip()
            if chunk:
                chunks.append(chunk)
            current = []
    print(f"Running {len(chunks)} practice statements")
    with engine.connect() as conn:
        for i, chunk in enumerate(chunks, start=1):
            frame = pd.read_sql(text(chunk), conn)
            print(f"\n--- Query {i}: {len(frame)} rows ---")
            print(frame.head(5).to_string(index=False))


if __name__ == "__main__":
    main()
