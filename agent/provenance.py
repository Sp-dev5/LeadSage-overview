"""
What produced a result file: the commit, whether the tree was dirty, which ICP, and the date.

A result CSV says what the scorer decided but not which version of the scorer decided it. That is
how a published number can spend two months describing code that changed the next day, with
nobody able to see it. Every row of a result file carries these four values, and agent.benchmark
prints a plain warning when they no longer match the code running now, or when the rows of one
file disagree with each other.

Nothing here writes: `rev-parse` and `status --porcelain` are reads. Outside a checkout, or with
no git at all, every value reads "unknown" and the run goes on.
"""

from __future__ import annotations

import hashlib
import subprocess
from collections import Counter
from datetime import date
from pathlib import Path

COLUMNS = ("commit", "dirty", "icp_hash", "scored_at")
RUNS_COLUMN = "runs_asked"
UNKNOWN = "unknown"
ROOT = Path(__file__).resolve().parent.parent


def _git(*args: str) -> str | None:
    """git's answer, or None when git is missing, slow or this folder is not a checkout."""
    try:
        done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def head_commit() -> str:
    return _git("rev-parse", "--short", "HEAD") or UNKNOWN


def dirty() -> str:
    """"true" when tracked files have uncommitted changes. This matters more than the commit: a
    setting that decides verdicts can sit in a modified file that is in nobody's history, so the
    commit on its own would name a state the run did not come from. Untracked files are left out:
    new data and local notes say nothing about which code ran."""
    out = _git("status", "--porcelain", "--untracked-files=no")
    return UNKNOWN if out is None else str(bool(out)).lower()


def file_hash(path: Path) -> str:
    """Short sha256 of the ICP as loaded. The config decides verdicts as much as the code does and
    --icp variants exist, so the file name alone does not say which rules ran."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    except OSError:
        return UNKNOWN


def stamp(icp_file: Path, today: date | None = None) -> dict[str, str]:
    """The four values to write into every row of a result file."""
    return {"commit": head_commit(), "dirty": dirty(), "icp_hash": file_hash(icp_file),
            "scored_at": (today or date.today()).isoformat()}


def stamp_of(rows: list[dict]) -> dict[str, str]:
    """The provenance a saved result file carries, read from its first row (every row of one run
    carries the same values). Empty when the file was written before provenance existed."""
    first = rows[0] if rows else {}
    kept = {c: (first.get(c) or "").strip() for c in COLUMNS}
    return kept if any(kept.values()) else {}


def mixed(rows: list[dict]) -> str:
    """A warning when the rows of one file came from more than one setup, or "" when they agree.

    One run stamps every row the same, so a file whose rows disagree had rows rerun and pasted in
    by hand. stamp_of reads only the first row, which would let such a file pass as one clean run.
    The date is left out: a rerun on the same code and ICP a day later is still the same setup.
    """
    if not any((row.get(c) or "").strip() for row in rows for c in COLUMNS):
        return ""
    found = []
    for column in ("commit", "icp_hash", "dirty"):
        counts = Counter((row.get(column) or "").strip() or UNKNOWN for row in rows)
        if len(counts) > 1:
            found.append(f"{column} " + ", ".join(f"{value} ({n} rows)" for value, n in counts.most_common()))
    if not found:
        return ""
    return "Warning: the rows in this file come from more than one run: " + "; ".join(found) + "."


def differences(stamped: dict[str, str], now: dict[str, str]) -> list[str]:
    """How the setup a result file came from differs from the one running now."""
    out = []
    if stamped.get("commit", UNKNOWN) != now["commit"]:
        out.append(f"commit {stamped.get('commit') or UNKNOWN}, you are on {now['commit']}")
    if stamped.get("icp_hash", UNKNOWN) != now["icp_hash"]:
        out.append(f"ICP {stamped.get('icp_hash') or UNKNOWN}, now {now['icp_hash']}")
    if "true" in (stamped.get("dirty"), now["dirty"]):
        out.append("uncommitted changes, so the commit does not name the whole setup")
    return out


def warning(stamped: dict[str, str], now: dict[str, str]) -> str:
    """One line to print above the numbers, or "" when the file matches the code running now. It
    is information, not a refusal: comparing an old run with a new one on purpose is normal."""
    if not stamped:
        return "Warning: this file carries no provenance. It was written before result files recorded one."
    if not (found := differences(stamped, now)):
        return ""
    return f"Warning: these rows were scored {stamped.get('scored_at') or UNKNOWN} with " + "; ".join(found) + "."
