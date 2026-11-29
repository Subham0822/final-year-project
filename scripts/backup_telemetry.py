"""Make and verify an online backup of a VoltPath telemetry SQLite database.

Run this from the deployment host with a destination on protected backup storage.
The caller owns encryption, off-host transfer, retention, and scheduling.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import tempfile
from pathlib import Path


def backup(source: Path, destination: Path) -> None:
    if not source.is_file():
        raise FileNotFoundError(f"Telemetry database does not exist: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        with sqlite3.connect(f"file:{source}?mode=ro", uri=True) as live, sqlite3.connect(temporary) as copy:
            live.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("SQLite backup failed integrity_check")
            copy.execute("SELECT COUNT(*) FROM measured_trips").fetchone()
        os.chmod(temporary, 0o600)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Gateway telemetry.sqlite path")
    parser.add_argument("destination", type=Path, help="Protected snapshot path")
    args = parser.parse_args()
    backup(args.source, args.destination)
    print(f"Verified backup: {args.destination}")
