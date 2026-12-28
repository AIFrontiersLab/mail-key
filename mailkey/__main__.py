"""Command line interface. Print results only after commit."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

from .inputs import Invalid, read_object
from .service import complete, deliver
from .store import history, inbox, session


def main():
    parser = argparse.ArgumentParser(prog="mailkey")
    parser.add_argument("--db", required=True, help="local SQLite file")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("deliver", help="submit or replay one request").add_argument("file", type=Path)
    commands.add_parser("complete", help="mark pending work done").add_argument("request_id")
    commands.add_parser("inbox", help="show pending work in delivery order")
    commands.add_parser("history", help="show committed events")
    args = parser.parse_args()
    try:
        if args.command == "deliver":
            message = read_object(args.file)
        with session(args.db) as db:
            if args.command == "deliver":
                result = deliver(db, message, args.file.name)
            elif args.command == "complete":
                result = complete(db, args.request_id)
            elif args.command == "inbox":
                result = inbox(db)
            else:
                result = history(db)
    except Invalid as exc:
        print("error:", exc, file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error) as exc:
        print("storage error:", exc, file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
