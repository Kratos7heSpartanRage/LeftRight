"""Prepare an online database: tables, topic catalog, simulated creators and Google Trends.

Run from backend/:  uv run python scripts/setup_database.py [--real-creators]

It asks for the address without showing it, so it stays out of your shell history. It is safe to
run again. ``--real-creators`` also loads data/processed/youtube_in_*.parquet, which must be
deleted or refreshed within 30 days of collection.
"""

import argparse
import getpass
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare an online PostgreSQL database.")
    parser.add_argument("--real-creators", action="store_true", help="also load the YouTube corpus")
    real = parser.parse_args().real_creators
    url = getpass.getpass("Paste the Neon connection string (it stays hidden), then press Enter: ")
    url = url.strip().removeprefix("psql ").strip("'\" ")
    if not url.startswith(("postgresql://", "postgres://")):
        sys.exit("That is not a PostgreSQL address. It should start with postgresql://")
    print(f"Database host: {make_url(url).host}")

    # Both are set, so a local address in .env cannot win over the one just typed.
    env = os.environ | {"DATABASE_URL": url, "DATABASE_URL_SYNC": url}
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "backend"), str(ROOT)])
    steps = [
        ("Creating tables", ["alembic", "upgrade", "head"]),
        ("Adding topics and simulated creators", ["app.seed"]),
        ("Loading Google Trends files", ["pipelines.etl.gtrends_csv_load"]),
    ]
    if real:
        steps.append(("Loading real creators", ["pipelines.etl.load_corpus"]))
    for label, args in steps:
        print(f"\n{label}...", flush=True)
        if subprocess.run(  # noqa: S603
            [sys.executable, "-m", *args], cwd=ROOT / "backend", env=env, check=False
        ).returncode:
            sys.exit(f"Stopped: '{label}' failed. Nothing after it ran.")
    print("\nDatabase ready.")


if __name__ == "__main__":
    main()
