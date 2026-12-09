"""
Taking in hand-written labels, comparing one labeller against another, and splitting the
labelled companies into a half we tune on and a half we keep sealed.

Nothing here calls a model or touches the network, and nothing is written unless every row
of the sheet checks out first.

Run it:  python -m agent.labels --merge sheet.csv --into blind_leads.csv
         python -m agent.labels --merge friend.csv --into blind_leads.csv --as second_label
         python -m agent.labels --agreement blind_leads.csv
         python -m agent.labels --agreement blind_leads.csv --between my_label second_label
         python -m agent.labels --split
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import sys
from pathlib import Path

from agent.files import write_text_atomic

DATA = Path(__file__).resolve().parent.parent / "data"
VERDICTS = ("qualify", "review", "disqualify")
SPLIT_PATH = DATA / "split.csv"
SPLIT_SEED = 11
TEST_IN_EVERY = 3
MADE_UP = ("labelled_leads.csv", "unseen_leads.csv", "unseen_leads_2.csv")
MODEL_LABELLED = ("test_leads.csv",)
LEFT_OUT_OF_SPLIT = {"test_leads.csv": "model-written labels"}
RELABELLED = "relabelled after its result was seen"
MODEL_LABEL = "label written by a model"
MEASURED_ON = "scorer changes were measured on it by name"
SEEN = {
    "Dovetail": "the competitor wording and the posted-roles rule were decided on it",
    "Tookitaki": RELABELLED,
    "Poll Everywhere": RELABELLED,
    "Zluri": RELABELLED,
    "Exotel": RELABELLED,
    "DimOrder": RELABELLED,
    "Pelago": "the second-model change was decided on it",
    "Mashgin": "the second-model change was decided on it",
    "WhiteLab Genomics": "the second-model change was decided on it",
    "Tempo": MODEL_LABEL,
    "RADAR": MODEL_LABEL,
    "Solve Intelligence": MODEL_LABEL,
    "Rocketlane": MEASURED_ON,
    "Tracksuit": MEASURED_ON,
    "Atlan": MEASURED_ON,
    "Locus": MEASURED_ON,
    "Fyle": MEASURED_ON,
    "Deputy": MEASURED_ON,
    "SkydropX": "the job-data change was decided on it",
    "Supabase": "the job-data change was decided on it",
    "Suger": "the competitor rule was checked on it",
    "RocketSDR": "the competitor rule was checked on it",
    "Bujeti": "the size rule was checked on it",
    "Wyvern": "the size rule was checked on it",
    "Output Labs": "the size rule was checked on it",
    "Superorder": "the size rule was checked on it",
    "SigNoz": "the size rule was checked on it",
    "Easol": "its error was studied and left unfixed on purpose",
    "Bulk MRO Industrial Supply": "its error was studied and left unfixed on purpose",
}
KEPT_LABEL = "model_label"
KEPT_WHY = "model_why"


class LabelError(Exception):
    """The sheet or the target file is wrong, so nothing was written."""


def _clean(value: str | None) -> str:
    return (value or "").strip()


def _label(value: str | None) -> str:
    return _clean(value).lower()


def read_rows(path: Path) -> tuple[list[dict], list[str]]:
    """Every row of a CSV, and its column names in the order they appear."""
    if not path.exists():
        raise LabelError(f"{path} does not exist.")
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return rows, list(reader.fieldnames or [])


def write_rows(path: Path, rows: list[dict], columns: list[str]) -> None:
    """Replace the file in one step, so a crash leaves the old file or the new one."""
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=columns, extrasaction="ignore", restval="", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    write_text_atomic(path, out.getvalue())


def check_sheet(target: list[dict], sheet: list[dict]) -> None:
    """Every problem with the sheet at once, so one run tells you everything to fix.

    The sheet's labels are read from its `my_label` column whatever column they are going into.
    """
    known = {_clean(row.get("name")).lower() for row in target}
    seen: set[str] = set()
    problems = []
    for line, row in enumerate(sheet, 2):
        name = _clean(row.get("name"))
        if not name:
            problems.append(f"line {line}: no name")
            continue
        key = name.lower()
        if key not in known:
            problems.append(f"line {line}: {name} is not in the target file")
        if key in seen:
            problems.append(f"line {line}: {name} appears twice in the sheet")
        seen.add(key)
        written = _clean(row.get("my_label"))
        if not written:
            problems.append(f"line {line}: {name} has no label")
        elif written.lower() not in VERDICTS:
            problems.append(f"line {line}: {name} has '{written}', not one of {', '.join(VERDICTS)}")
    if problems:
        raise LabelError("Nothing written. Fix the sheet:\n  " + "\n  ".join(problems))


def set_aside(rows: list[dict], columns: list[str]) -> int:
    """Move labels already sitting in `my_label` into `model_label`, so a hand merge never
    writes over them. Returns how many moved.

    Refuses when `model_label` already holds something: moving a second time would throw away
    the first set.
    """
    filled = [row for row in rows if _clean(row.get("my_label"))]
    if not filled:
        return 0
    already = [row for row in rows if _clean(row.get(KEPT_LABEL))]
    if already:
        raise LabelError(
            f"Nothing written. {KEPT_LABEL} already holds {len(already)} label(s), so labels have "
            f"been set aside once already. Moving them again would lose that first set.")
    for column in (KEPT_LABEL, KEPT_WHY):
        if column not in columns:
            columns.append(column)
    for row in rows:
        row[KEPT_LABEL] = _clean(row.get("my_label"))
        row[KEPT_WHY] = _clean(row.get("why"))
        row["my_label"] = ""
        row["why"] = ""
    return len(filled)


def merge(target_path: Path, sheet_path: Path, column: str = "my_label") -> list[str]:
    """Put the sheet's labels into the target file under `column`. Writes nothing on any problem."""
    if target_path.name in MADE_UP:
        raise LabelError(f"{target_path.name} holds made-up companies and is not relabelled here. "
                         "Those sets stay as they are and are reported separately.")
    rows, columns = read_rows(target_path)
    sheet, _ = read_rows(sheet_path)
    if not sheet:
        raise LabelError(f"{sheet_path.name} has no rows.")
    check_sheet(rows, sheet)

    lines = []
    if column == "my_label":
        moved = set_aside(rows, columns)
        if moved:
            lines.append(f"Moved {moved} existing label(s) to {KEPT_LABEL}/{KEPT_WHY}.")
    why_column = "why" if column == "my_label" else f"{column}_why"
    for extra in (column, why_column):
        if extra not in columns:
            columns.append(extra)

    by_name = {_clean(row.get("name")).lower(): row for row in rows}
    for row in sheet:
        target = by_name[_clean(row["name"]).lower()]
        target[column] = _label(row.get("my_label"))
        target[why_column] = _clean(row.get("why"))
    write_rows(target_path, rows, columns)
    counts = tally(rows, column)
    lines.append(f"Wrote {len(sheet)} label(s) into {column} of {target_path.name}.")
    lines.append("  " + "  ".join(f"{verdict} {counts[verdict]}" for verdict in VERDICTS))
    return lines


def tally(rows: list[dict], column: str) -> dict[str, int]:
    """How many of each verdict sit in one label column."""
    counts = {verdict: 0 for verdict in VERDICTS}
    for row in rows:
        label = _label(row.get(column))
        if label in VERDICTS:
            counts[label] += 1
    return counts


def compare(rows: list[dict], left: str, right: str) -> tuple[dict[str, dict[str, int]], list[tuple[str, str, str]]]:
    """A table of `left` against `right`, and every row where the two differ.

    Only rows carrying a real verdict in both columns are counted.
    """
    table = {a: {b: 0 for b in VERDICTS} for a in VERDICTS}
    differences = []
    for row in rows:
        a, b = _label(row.get(left)), _label(row.get(right))
        if a not in VERDICTS or b not in VERDICTS:
            continue
        table[a][b] += 1
        if a != b:
            differences.append((_clean(row.get("name")), a, b))
    return table, differences


def agreement_lines(rows: list[dict], left: str, right: str) -> list[str]:
    """The agreement table, the headline count, and the disagreements by name."""
    table, differences = compare(rows, left, right)
    compared = sum(sum(row.values()) for row in table.values())
    if not compared:
        return [f"No company has a label in both {left} and {right}."]
    same = sum(table[verdict][verdict] for verdict in VERDICTS)
    lines = [f"{compared} compared. Agree on {same} ({same / compared:.0%}).", "",
             f"| {left} \\ {right} | " + " | ".join(VERDICTS) + " |", "|---|---|---|---|"]
    lines += [f"| {verdict} | " + " | ".join(str(table[verdict][other]) for other in VERDICTS) + " |"
              for verdict in VERDICTS]
    if differences:
        lines += ["", f"Disagreements ({len(differences)}):"]
        lines += [f"  {name}: {left} {a}, {right} {b}" for name, a, b in sorted(differences)]
    return lines


def make_split(rows: list[dict], column: str = "my_label", seed: int = SPLIT_SEED,
               seen: dict[str, str] = SEEN) -> dict[str, str]:
    """Which companies are for tuning (dev) and which are the sealed test half.

    Stratified: each verdict is divided separately, so both halves hold the same mix of qualify,
    review and disqualify. That matters more than it looks. Qualify is the rarest label and the
    one Phase 3 works on, so a split that happened to put most of the qualifies in the sealed half
    would leave almost nothing to tune against.

    Within a verdict the order comes from a hash of the name, so the same companies always divide
    the same way. The order does shift when companies are added, which is the price of an exact
    mix; it costs nothing here because the split is written once, from the finished pool, and
    never rewritten.

    A company in `seen` always goes to dev: a decision was already made on it, so it is not held
    out. Each verdict's test share is still one in TEST_IN_EVERY of all its companies, drawn from
    the unseen ones only, and smaller only if too few are unseen.
    """
    seen_names = {name.lower() for name in seen}
    by_label: dict[str, set[str]] = {}
    for row in rows:
        name = _clean(row.get("name"))
        if name and _label(row.get(column)) in VERDICTS:
            by_label.setdefault(_label(row.get(column)), set()).add(name)
    chosen: dict[str, str] = {}
    for label in VERDICTS:
        names = sorted(by_label.get(label, ()),
                       key=lambda name: hashlib.sha256(f"{seed}:{name.lower()}".encode()).hexdigest())
        wanted = round(len(names) / TEST_IN_EVERY)
        unseen = [name for name in names if name.lower() not in seen_names]
        held_out = set(unseen[:wanted])
        for name in names:
            chosen[name] = "test" if name in held_out else "dev"
    return chosen


def kept_in_dev_lines(rows: list[dict], seen: dict[str, str] = SEEN) -> list[str]:
    """One line per seen company in the pool, with why it cannot be held out. Printed on every
    split run, so moving a company to dev is never silent."""
    in_pool = {_clean(row.get("name")).lower() for row in rows if _label(row.get("my_label")) in VERDICTS}
    return [f"kept in dev: {name} ({why})" for name, why in sorted(seen.items()) if name.lower() in in_pool]


def write_split(assignment: dict[str, str], path: Path = SPLIT_PATH) -> None:
    """Write the split once and never again.

    Rewriting it after seeing a result would turn the sealed half into one more set we tuned on,
    so this refuses rather than overwrite.
    """
    if path.exists():
        raise LabelError(f"{path.name} already exists and is never rewritten. The test half is "
                         "sealed. Delete it by hand only if you accept that it no longer is.")
    if not assignment:
        raise LabelError("No labelled company to split.")
    rows = [{"name": name, "split": side} for name, side in sorted(assignment.items())]
    write_rows(path, rows, ["name", "split"])


def load_split(path: Path = SPLIT_PATH) -> dict[str, str]:
    """Lowercased company name -> dev or test. Empty when no split has been written yet."""
    if not path.exists():
        return {}
    rows, _ = read_rows(path)
    return {_clean(row.get("name")).lower(): _label(row.get("split"))
            for row in rows if _clean(row.get("name"))}


def in_split(rows: list[dict], side: str, path: Path = SPLIT_PATH) -> list[dict]:
    """Only the rows on one side of the split. Raises when no split has been written."""
    assignment = load_split(path)
    if not assignment:
        raise LabelError(f"No {path.name} yet, so there is no {side} half. "
                         "Write it with: python -m agent.labels --split")
    return [row for row in rows if assignment.get(_clean(row.get("name")).lower()) == side]


def _split_summary(assignment: dict[str, str], rows: list[dict], column: str) -> list[str]:
    """A company can appear in more than one lead file, sometimes unlabelled in one of them, so
    only real verdicts are recorded here. Taking every row would let a blank overwrite a label
    and the verdict columns would not add up to the totals."""
    label_of = {}
    for row in rows:
        label = _label(row.get(column))
        if label in VERDICTS:
            label_of[_clean(row.get("name"))] = label
    lines = [f"{len(assignment)} companies: "
             f"dev {sum(s == 'dev' for s in assignment.values())}, "
             f"test {sum(s == 'test' for s in assignment.values())}.", "",
             "| side | " + " | ".join(VERDICTS) + " |", "|---|---|---|---|"]
    for side in ("dev", "test"):
        names = [name for name, chosen in assignment.items() if chosen == side]
        counts = {verdict: sum(label_of.get(name) == verdict for name in names) for verdict in VERDICTS}
        lines.append(f"| {side} | " + " | ".join(str(counts[verdict]) for verdict in VERDICTS) + " |")
    return lines


def labelled_files(data: Path = DATA) -> list[Path]:
    """The real-company lead files, newest convention first. The made-up sets are left out, and so
    is every file in LEFT_OUT_OF_SPLIT."""
    return [path for path in sorted(data.glob("*leads*.csv"))
            if path.name not in MADE_UP and path.name not in LEFT_OUT_OF_SPLIT
            and not path.name.startswith("eval_results")]


def excluded_lines(data: Path = DATA) -> list[str]:
    """One line per lead file present in data/ that the split leaves out on purpose, with why.
    Printed on every split run, so the exclusion is never silent."""
    return [f"excluded: {name} ({why})" for name, why in sorted(LEFT_OUT_OF_SPLIT.items())
            if (data / name).exists()]


def still_model_labelled(paths: list[Path]) -> list[str]:
    """Files whose my_label a model wrote and nobody has relabelled yet. A file in MODEL_LABELLED
    counts as relabelled once --merge has moved the model's labels aside into model_label, so no
    code change is needed after the relabel."""
    waiting = []
    for path in paths:
        if path.name in MODEL_LABELLED:
            rows, _ = read_rows(path)
            if not any(_clean(row.get(KEPT_LABEL)) for row in rows):
                waiting.append(path.name)
    return waiting


def check_split_inputs(paths: list[Path]) -> None:
    """Refuse a split built on labels a model wrote. The split is written once, so model labels
    in its test half would become the yardstick for good."""
    if waiting := still_model_labelled(paths):
        raise LabelError(f"{', '.join(waiting)} still holds labels a model wrote. Relabel it by hand and "
                         f"merge the sheet with --merge first; the split is written once and would "
                         f"lock those labels in.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Merge hand labels, compare labellers, write the split.")
    ap.add_argument("--merge", metavar="SHEET", help="a filled labelling sheet (CSV path)")
    ap.add_argument("--into", metavar="CSV", help="the lead CSV in data/ to merge into")
    ap.add_argument("--as", dest="column", default="my_label",
                    help="the column to write (default my_label; use second_label for another labeller)")
    ap.add_argument("--agreement", metavar="CSV", help="compare two label columns in a lead CSV in data/")
    ap.add_argument("--between", nargs=2, metavar=("LEFT", "RIGHT"), default=["my_label", KEPT_LABEL],
                    help=f"which two columns to compare (default my_label {KEPT_LABEL})")
    ap.add_argument("--split", action="store_true", help=f"write {SPLIT_PATH.name} once, from every labelled file (the test half is held out from tuning from then on; companies in it may already have shaped rules)")
    ap.add_argument("--dry-run", action="store_true", help="with --split: show the split without writing it")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        if args.merge:
            if not args.into:
                raise LabelError("--merge needs --into, naming the lead CSV in data/ to merge into.")
            for line in merge(DATA / args.into, Path(args.merge), args.column):
                print(line)
        elif args.agreement:
            rows, _ = read_rows(DATA / args.agreement)
            print("\n".join(agreement_lines(rows, *args.between)))
        elif args.split:
            rows = []
            paths = labelled_files(DATA)
            for path in paths:
                found, _ = read_rows(path)
                rows += found
            assignment = make_split(rows)
            print("\n".join(_split_summary(assignment, rows, "my_label")))
            if excluded := excluded_lines(DATA):
                print("\n" + "\n".join(excluded))
            if kept := kept_in_dev_lines(rows):
                print("\n" + "\n".join(kept))
            if args.dry_run:
                if waiting := still_model_labelled(paths):
                    print(f"\nNot writable yet: {', '.join(waiting)} still holds labels a model wrote.")
                print(f"\nDry run: {SPLIT_PATH.name} not written.")
            else:
                check_split_inputs(paths)
                write_split(assignment)
                print(f"\nWrote {SPLIT_PATH}. It is never rewritten.")
        else:
            ap.print_help()
    except LabelError as e:
        print(f"\n{e}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
