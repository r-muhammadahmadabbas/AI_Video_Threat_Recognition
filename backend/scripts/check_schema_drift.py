"""Compare SQLAlchemy metadata to the live database.

Startup still uses create_all for local/dev convenience. This check reports
tables present in models but missing in the DB (and vice versa). Prefer
`alembic upgrade head` for shared/staging/production databases.

    python -m scripts.check_schema_drift
"""

from __future__ import annotations

import asyncio
import sys

from sqlalchemy import inspect

from app.db.base import Base
from app.db.session import close_db, engine, init_db


async def check_drift() -> int:
    await init_db()
    try:
        async with engine.connect() as conn:
            existing = await conn.run_sync(
                lambda sync_conn: set(inspect(sync_conn).get_table_names())
            )

        expected = set(Base.metadata.tables.keys())
        missing = sorted(expected - existing)
        extra = sorted(existing - expected)

        print(f"Expected tables: {len(expected)}")
        print(f"Present tables:  {len(existing)}")
        if missing:
            print("Missing from database:")
            for name in missing:
                print(f"  - {name}")
        if extra:
            print("Extra in database (not in models):")
            for name in extra:
                print(f"  - {name}")

        if missing:
            print(
                "\nDrift detected. For shared environments run: alembic upgrade head",
                file=sys.stderr,
            )
            return 1

        print("No missing model tables.")
        return 0
    finally:
        await close_db()


def main() -> None:
    raise SystemExit(asyncio.run(check_drift()))


if __name__ == "__main__":
    main()
