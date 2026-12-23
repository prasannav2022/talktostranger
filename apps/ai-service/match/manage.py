"""Trusted operator CLI for administration and offline training."""

import argparse
from uuid import UUID

from dotenv import load_dotenv

from .db import active, init, me, now, tx
from .engine import finish


def main():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["init", "grant-admin", "suspend", "restore", "train"])
    parser.add_argument("id", nargs="?", type=UUID)
    args = parser.parse_args()
    if args.command == "init":
        return init()
    if args.command == "train":
        from .learning import train

        return print(train())
    with tx() as db:
        row = me(db, args.id)
        if not row:
            parser.error("Unknown account UUID")
        if args.command == "grant-admin":
            if row["guest"]:
                parser.error("Guests cannot administer the service")
            db.execute("UPDATE accounts SET admin=true WHERE id=%s", (args.id,))
        if args.command in ("suspend", "restore"):
            db.execute(
                "UPDATE accounts SET suspended=%s,queued=NULL,wide_search=false WHERE id=%s",
                (args.command == "suspend", args.id),
            )
            call = active(db, args.id)
            if call:
                finish(db, call["id"], now(db))


if __name__ == "__main__":
    main()
