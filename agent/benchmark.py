"""Precision, recall and false positives for the scorer, from the saved evaluation results.

Reads the data/eval_results_*.csv files that agent.evaluate writes (your label next to the
scorer's verdict) and prints a confusion matrix and the numbers that matter for a sales team:
how many leads it sends to a rep that should have been dropped, and how many good leads it drops.
Nothing here calls a model.

Run on its own it reports the published sets in three groups: the real companies labelled blind,
the other real companies and the made-up ones. Real and made-up companies are never summed.

Each set's numbers come with a warning line when the file's own provenance (commit, ICP hash,
dirty tree) no longer matches the code running now, so a stale run is never quoted quietly. A file
whose rows came from more than one run, a labelled lead the run failed on, and a lead that got
fewer runs than were asked for each get a warning line too.

Run it:  python -m agent.benchmark
         python -m agent.benchmark --files eval_results_real_leads_fetched_jobs_second_ollama.csv
         python -m agent.benchmark --split dev
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import NamedTuple

from agent import provenance
from agent.labels import load_split

DATA = Path(__file__).resolve().parent.parent / "data"
VERDICTS = ("qualify", "review", "disqualify")
GROUPS = {
    "50 real companies, labelled blind": ("eval_results_blind_leads_fetched_jobs_second_ollama.csv",),
    "10 real companies": ("eval_results_real_leads_fetched_jobs_second_ollama.csv",),
    "47 made-up companies": ("eval_results_labelled_leads_second_ollama.csv",
                             "eval_results_unseen_leads_second_ollama.csv",
                             "eval_results_unseen_leads_2_second_ollama.csv"),
}
HUMAN_SETS = {name: title for title, names in GROUPS.items() for name in names}
NOT_MEASURABLE = "not measurable"


class Pair(NamedTuple):
    label: str
    verdict: str


class Rates(NamedTuple):
    tp: int
    fp: int
    fn: int
    tn: int

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _on_side(rows: list[dict], split: str) -> list[dict]:
    """With `split`, only the companies on that side of data/split.csv; a made-up set is not in the
    split at all, so it drops out entirely."""
    if not split:
        return rows
    assignment = load_split()
    return [r for r in rows if assignment.get((r.get("name") or "").strip().lower()) == split]


def read_pairs(path: Path, column: str = "ollama_verdict", split: str = "") -> list[Pair]:
    """Your label and the scorer's verdict for every row that has both."""
    return [Pair(r["my_label"].strip(), r[column].strip()) for r in _on_side(_read(path), split)
            if r.get("my_label", "").strip() in VERDICTS and r.get(column, "").strip() in VERDICTS]


def no_verdict(rows: list[dict], column: str = "ollama_verdict") -> list[str]:
    """Labelled leads the run failed on. read_pairs leaves them out, so without this line the
    numbers would quietly describe fewer leads than the set holds."""
    return [(r.get("name") or "").strip() for r in rows
            if (r.get("my_label") or "").strip() in VERDICTS and (r.get(column) or "").strip() not in VERDICTS]


def short_of_runs(rows: list[dict], column: str = "ollama_votes") -> list[tuple[str, int, int]]:
    """Leads whose votes add up to fewer runs than were asked for, because a run failed: (name,
    runs that counted, runs asked). A file written before runs were recorded gives nothing."""
    short = []
    for r in rows:
        asked = (r.get(provenance.RUNS_COLUMN) or "").strip()
        counted = (r.get(column) or "").partition("/")[2].strip()
        if asked.isdigit() and counted.isdigit() and int(counted) < int(asked):
            short.append(((r.get("name") or "").strip(), int(counted), int(asked)))
    return short


def file_notes(path: Path, now: dict[str, str], split: str = "") -> list[str]:
    """Every warning for one result file: stale provenance, rows from more than one run, labelled
    leads with no verdict, and leads that got fewer runs than asked. Nothing when the file has no
    rows on this side of the split."""
    everything = _read(path)
    rows = _on_side(everything, split)
    if not rows:
        return []
    notes = [provenance.warning(provenance.stamp_of(everything), now)]
    if mix := provenance.mixed(everything):
        notes.append(f"{mix[:-1]} ({path.name}).")
    if failed := no_verdict(rows):
        notes.append(f"Warning: {len(failed)} labelled lead(s) have no verdict because the run failed on them, "
                     f"so they are left out of these numbers: {', '.join(failed)}.")
    if short := short_of_runs(rows):
        notes.append(f"Warning: {len(short)} lead(s) got fewer runs than were asked for, so their majority "
                     "rests on fewer votes: " + ", ".join(f"{name} ({got} of {asked})" for name, got, asked in short)
                     + ".")
    return [note for note in notes if note]


def read_stamp(path: Path) -> dict[str, str]:
    """What produced this result file, as it recorded it. Empty for a file written before result
    files carried provenance."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        return provenance.stamp_of(list(csv.DictReader(f)))


def confusion(pairs: list[Pair]) -> dict[str, dict[str, int]]:
    """Rows are your labels, columns the scorer's verdicts."""
    table = {label: {verdict: 0 for verdict in VERDICTS} for label in VERDICTS}
    for p in pairs:
        table[p.label][p.verdict] += 1
    return table


def rates(pairs: list[Pair], positive: set[str]) -> Rates:
    """Counts for one yes/no question: is the lead in `positive`, by your label and by the scorer?"""
    tp = sum(p.label in positive and p.verdict in positive for p in pairs)
    fp = sum(p.label not in positive and p.verdict in positive for p in pairs)
    fn = sum(p.label in positive and p.verdict not in positive for p in pairs)
    return Rates(tp, fp, fn, len(pairs) - tp - fp - fn)


def exact(pairs: list[Pair]) -> int:
    return sum(p.label == p.verdict for p in pairs)


def shares(r: Rates) -> tuple[str, str]:
    """Precision and recall as printed. With no lead labelled yes there is nothing to measure,
    and with no lead called yes there is no precision; neither is the same as scoring 0%."""
    labelled, called = r.tp + r.fn, r.tp + r.fp
    precision = f"{r.precision:.0%}" if labelled and called else NOT_MEASURABLE
    recall = f"{r.recall:.0%}" if labelled else NOT_MEASURABLE
    return precision, recall


def report(pairs: list[Pair]) -> str:
    worth = rates(pairs, {"qualify", "review"})
    qualify = rates(pairs, {"qualify"})
    table = confusion(pairs)
    lines = [f"{len(pairs)} leads. Exact match {exact(pairs)} ({exact(pairs) / len(pairs):.0%}).", "",
             "| Your label \\ scorer | " + " | ".join(VERDICTS) + " |", "|---|---|---|---|"]
    lines += [f"| {label} | " + " | ".join(str(table[label][v]) for v in VERDICTS) + " |" for label in VERDICTS]
    lines += ["", "| Question | Precision | Recall | False positives | False negatives |", "|---|---|---|---|---|",
              f"| Worth a rep's time (qualify or review) | " + " | ".join(shares(worth))
              + f" | {worth.fp} | {worth.fn} |",
              "| Qualify | " + " | ".join(shares(qualify)) + f" | {qualify.fp} | {qualify.fn} |"]
    return "\n".join(lines)


def sections(files: str) -> dict[str, tuple[str, ...]]:
    """What to report: the published groups, or each file asked for on its own."""
    if not files:
        return GROUPS
    return {part.strip(): (part.strip(),) for part in files.split(",")}


def one_kind(names: list[str]) -> bool:
    """Whether a total over these files is honest: none of them, or all of them, from one group."""
    return len({HUMAN_SETS.get(n, "") for n in names}) == 1


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", default="",
                    help="comma-separated result files in data/ (default: the published sets)")
    ap.add_argument("--split", choices=["dev", "test"],
                    help="only the companies on one side of data/split.csv")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if args.split and not load_split():
        print("No data/split.csv yet. Write it with: python -m agent.labels --split")
        raise SystemExit(1)
    now = provenance.stamp(DATA / "icp.json")
    wanted = sections(args.files)
    every: list[Pair] = []
    for heading, names in wanted.items():
        pairs, notes = [], []
        for name in names:
            pairs += read_pairs(DATA / name, split=args.split or "")
            for note in file_notes(DATA / name, now, args.split or ""):
                if note not in notes:
                    notes.append(note)
        title = heading + (f" ({args.split} half)" if args.split else "")
        if not pairs:
            print(f"## {title}\n\n" + "".join(f"{note}\n\n" for note in notes)
                  + f"No leads in this set{' on that side of the split' if args.split else ''}.\n")
            continue
        every += pairs
        print(f"## {title}\n\n" + "".join(f"{note}\n\n" for note in notes) + f"{report(pairs)}\n")
    if args.files and len(wanted) > 1 and every and one_kind([n for names in wanted.values() for n in names]):
        print(f"## All together\n\n{report(every)}")


if __name__ == "__main__":
    main()
