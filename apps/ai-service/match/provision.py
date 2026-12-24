"""One-shot schema setup with credentials unavailable to the runtime."""

import os

from psycopg import sql

from .db import connect, init


def main():
    password = os.environ["APP_PASSWORD"]
    if len(password) < 32 or password == os.environ.get("OWNER_PASSWORD"):
        raise RuntimeError("Use distinct random owner and application credentials")
    with connect() as db:
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='vt_runtime'").fetchone():
            db.execute("CREATE ROLE vt_runtime LOGIN")
        db.execute(sql.SQL("ALTER ROLE vt_runtime WITH PASSWORD {}").format(sql.Literal(password)))
        db.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    init()
    with connect() as db:
        db.execute("GRANT USAGE ON SCHEMA public TO vt_runtime")
        db.execute("""GRANT SELECT,INSERT,UPDATE,DELETE ON accounts,guests,identities,sessions,busy,
        safety,observations,models,contributors,policy,changes TO vt_runtime""")
        db.execute("GRANT SELECT ON matching_accounts TO vt_runtime")
        if os.getenv("AUTH_MODE") == "local":
            db.execute("GRANT SELECT,INSERT ON local_login TO vt_runtime")


if __name__ == "__main__":
    main()
