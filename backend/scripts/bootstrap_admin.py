"""Create the first admin user when the users table is empty.

Does not run automatically on startup — invoke explicitly after the API
can reach the database:

    python -m scripts.bootstrap_admin --email admin@example.com --password '...'

Fails closed if any user already exists.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import func, select

from app.auth import get_password_hash
from app.db.models import User, UserRole
from app.db.session import async_session_maker, close_db, init_db


async def bootstrap(email: str, password: str, full_name: str | None) -> int:
    await init_db()
    try:
        async with async_session_maker() as session:
            total = await session.scalar(select(func.count()).select_from(User))
            if total and total > 0:
                print(
                    f"Refusing to bootstrap: {total} user(s) already exist.",
                    file=sys.stderr,
                )
                return 1

            user = User(
                email=email,
                hashed_password=get_password_hash(password),
                full_name=full_name,
                role=UserRole.ADMIN,
                is_active=True,
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)
            print(f"Created admin user id={user.id} email={user.email}")
            return 0
    finally:
        await close_db()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--full-name", default="Administrator")
    args = parser.parse_args()

    if len(args.password) < 8:
        print("Password must be at least 8 characters.", file=sys.stderr)
        raise SystemExit(1)

    raise SystemExit(
        asyncio.run(bootstrap(args.email, args.password, args.full_name))
    )


if __name__ == "__main__":
    main()
