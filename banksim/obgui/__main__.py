"""Start the app: uv run python -m obgui"""

import argparse
from datetime import date
from pathlib import Path

from .bank import Bank
from .db import connect
from .gui import App

DEFAULT_DB = Path(__file__).resolve().parent.parent / "obgui.db"


def main():
    parser = argparse.ArgumentParser(prog="obgui", description="OBGUI, a desktop bank simulator.")
    parser.add_argument(
        "--db", default=str(DEFAULT_DB), help="database file (default: %(default)s)"
    )
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        metavar="YYYY-MM-DD",
        help="pretend today is this date, to see interest build up",
    )
    args = parser.parse_args()

    today = (lambda: args.date) if args.date else date.today
    App(Bank(connect(args.db), today), simulated=args.date is not None).mainloop()


if __name__ == "__main__":
    main()
