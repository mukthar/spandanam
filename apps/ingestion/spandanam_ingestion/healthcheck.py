"""Check that ingestion can reach PostgreSQL with the API's shared settings and engine.

    python -m spandanam_ingestion.healthcheck

Exits 0 when the database answers, 1 when it doesn't, 2 when configuration is invalid.
"""
import sys

from app.core.config import SettingsError
from app.core.database import check_database


def main() -> int:
    try:
        ok = check_database()
    except SettingsError as exc:
        print(f"ingestion healthcheck: {exc}", file=sys.stderr)
        return 2
    if ok:
        print("ingestion healthcheck: database ok")
        return 0
    print("ingestion healthcheck: database unreachable", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
