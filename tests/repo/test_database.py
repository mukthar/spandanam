"""Proves scripts/check.sh started a real, empty PostgreSQL for the tests."""
import os

import psycopg


def test_throwaway_database_is_reachable():
    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    assert "127.0.0.1" in url, "tests must only ever use the local throwaway database"
    with psycopg.connect(url, connect_timeout=5) as conn:
        assert conn.execute("select 1").fetchone() == (1,)
