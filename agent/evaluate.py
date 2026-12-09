"""
Compare the scorer against your hand labels.

Scores every lead in data/labelled_leads.csv, then shows where it disagrees with you.

Run it:  python -m agent.evaluate
         python -m agent.evaluate --file unseen_leads.csv --runs 3
         python -m agent.evaluate --icp my_icp.json   compare an ICP variant
         python -m agent.evaluate --file real_leads.csv --text fetched   score the real website
Needs `ollama serve` running.
Results are also saved to data/eval_results_<file>_ollama.csv. Every row carries the commit, the
ICP's hash, whether the tree was dirty and the date, so a stale file cannot pass for a fresh one.
A run with --names is saved with a _names tag, so a look at a few leads never replaces the full
file. If Ollama cannot be reached the run stops: the leads already scored are saved with a
_partial tag and the full file is left as it was.

--text fetched scores each lead's website (its `url` column) instead of the typed
description. Pages are cached in data/pages/ so every run scores the same text;
--refetch downloads them again. A failed fetch falls back to the typed description.

--jobs signals_leads.csv adds each lead's open sales roles from its job board (see
agent/signals.py). Roles found fill an unknown sales motion; none found changes nothing.

Location is a filter, not a criterion: grades compare verdicts only, and leads outside
the ICP region are listed separately (the region filter would hide them).
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from agent.labels import LabelError, in_split
from agent.llm import OllamaUnreachable
from agent.pipeline import lead_text
from agent.provenance import COLUMNS as PROVENANCE_COLUMNS, RUNS_COLUMN, stamp
from agent.score_lead import Company, LeadScore, load_icp, locate, score_lead, score_with_second_opinion
from agent.signals import hiring_for, rows_by_name

DATA = Path(__file__).resolve().parent.parent / "data"
PROVIDER = "ollama"
ORDER = {"disqualify": 0, "review": 1, "qualify": 2}


class Result(NamedTuple):
    verdict: str
    fit: int | None
    grade: str
    votes: str


def _grade(label: str, verdict: str) -> str:
    """OK = same, near = one step apart (e.g. review vs qualify), MISS = opposite."""
    if verdict not in ORDER:
        return "ERR"
    gap = abs(ORDER[label] - ORDER[verdict])
    return "OK" if gap == 0 else "near" if gap == 1 else "MISS"


def detail_of(score: LeadScore) -> dict:
    """The parts of a score that explain the verdict, so the results file can be read instead of
    the run log when working out why a lead came out wrong. Nothing here is a new model call."""
    return {"criteria": {c.criterion: c.score for c in score.criteria},
            "quotes": {c.criterion: c.quote for c in score.criteria},
            "facts": dict(score.facts),
            "disqualifier": score.disqualifier_reason if score.disqualifier_hit else "",
            "review_flags": "; ".join(score.review_flags),
            "rejected_quotes": len(score.rejected_quotes)}


def detail_names(details: list[dict]) -> tuple[list[str], list[str]]:
    """The criterion and fact names seen across every scored lead, first-seen order kept so the
    columns are the same from run to run."""
    criteria: list[str] = []
    facts: list[str] = []
    for detail in details:
        for name in detail.get("criteria", {}):
            if name not in criteria:
                criteria.append(name)
        for name in detail.get("facts", {}):
            if name not in facts:
                facts.append(name)
    return criteria, facts


def detail_header(criteria: list[str], facts: list[str]) -> list[str]:
    return ([f"score_{name.replace(' ', '_')}" for name in criteria]
            + [f"quote_{name.replace(' ', '_')}" for name in criteria]
            + ["disqualifier", "review_flags", "rejected_quotes"]
            + [f"fact_{name}" for name in facts])


def detail_row(detail: dict, criteria: list[str], facts: list[str]) -> list:
    return ([detail.get("criteria", {}).get(name, "") for name in criteria]
            + [detail.get("quotes", {}).get(name, "") for name in criteria]
            + [detail.get("disqualifier", ""), detail.get("review_flags", ""),
               detail.get("rejected_quotes", "")]
            + [detail.get("facts", {}).get(name, "") for name in facts])


def write_results(path: Path, results: list[dict], produced_by: dict[str, str], runs: int = 1) -> None:
    """One row per lead: your label beside the verdict, the detail that explains it, and what
    produced the file (the same four values on every row, since one file is one run). The last
    column is how many runs each lead was asked for, so a lead whose votes add up to fewer (a run
    failed) can be spotted by agent.benchmark."""
    criteria, facts = detail_names([o["detail"] for o in results])
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "my_label", "text_source", "sales_roles", "country", "in_region"]
                   + [f"{PROVIDER}_{c}" for c in ("verdict", "fit", "grade", "votes")]
                   + detail_header(criteria, facts) + list(PROVENANCE_COLUMNS) + [RUNS_COLUMN])
        for o in results:
            w.writerow([o["name"], o["label"], o["text_source"], o["sales_roles"], o["country"], o["in_region"]]
                       + list(o["result"]) + detail_row(o["detail"], criteria, facts)
                       + [produced_by[c] for c in PROVENANCE_COLUMNS] + [runs])


def result_path(lead_file: Path, icp_file: Path, text: str, jobs: str | None, second_opinion: bool,
                split: str | None, names: str | None, stopped: bool) -> Path:
    """Where a run's results go. A run over some leads only (--names) or one that stopped because
    Ollama went away gets its own tag, so it can never overwrite the full file for that set."""
    tags = ("" if icp_file.name == "icp.json" else f"_{icp_file.stem}",
            "_fetched" if text == "fetched" else "",
            "_jobs" if jobs else "",
            "_second" if second_opinion else "",
            f"_{split}" if split else "",
            "_names" if names else "",
            "_partial" if stopped else "")
    return DATA / f"eval_results_{lead_file.stem}{''.join(tags)}_{PROVIDER}.csv"


def grade_rows(rows: list[dict], icp, report=print) -> list[dict]:
    """Score each labelled row the way the app does (website text, second opinion on borderline
    leads) and grade it against the label. Ollama being down stops the run; any other failure
    is graded ERR and the run goes on."""
    labelled = [r for r in rows if r.get("my_label", "").strip()]
    results = []
    for i, r in enumerate(labelled, 1):
        label = r["my_label"].strip().lower()
        description, _ = lead_text(r, "fetched")
        company = Company(name=r["name"], industry=r["industry"], size=r["size"], location=r["location"],
                          description=description)
        try:
            score = score_with_second_opinion(icp, company)
            verdict, fit = score.verdict, score.fit
        except OllamaUnreachable:
            raise
        except Exception as e:
            verdict, fit = "error", None
            report(f"  failed on {r['name']}: {str(e)[:90]}")
        grade = _grade(label, verdict)
        report(f"[{i}/{len(labelled)}] {r['name']}: you {label}, scorer {verdict}"
               + (f" {fit}" if fit is not None else "") + f" ({grade})")
        results.append({"name": r["name"], "label": label, "verdict": verdict, "fit": fit, "grade": grade})
    return results


def grade_summary(results: list[dict]) -> list[str]:
    """The totals line, then one line per opposite verdict."""
    grades = [r["grade"] for r in results]
    lines = [f"OK {grades.count('OK')}  near {grades.count('near')}  MISS {grades.count('MISS')}  "
             f"errors {grades.count('ERR')}  (of {len(results)})"]
    lines += [f"MISS: {r['name']}: you {r['label']}, scorer {r['verdict']} {r['fit']}"
              for r in results if r["grade"] == "MISS"]
    return lines


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--detail", action="store_true", help="print per-criterion scores for leads that aren't OK")
    ap.add_argument("--names", help="comma-separated company names to score (default: all labelled)")
    ap.add_argument("--file", default="labelled_leads.csv", help="lead CSV in data/ (default: labelled_leads.csv)")
    ap.add_argument("--icp", default="icp.json", help="ICP JSON in data/ (default: icp.json); use a variant to compare rules")
    ap.add_argument("--runs", type=int, default=1, help="score each lead N times and take the majority verdict")
    ap.add_argument("--text", choices=["typed", "fetched"], default="typed",
                    help="score the typed description (default) or the lead's website (needs a url column)")
    ap.add_argument("--refetch", action="store_true", help="with --text fetched: ignore cached pages, download again")
    ap.add_argument("--jobs", metavar="CSV", help="signals CSV in data/ (name,job_board): add open sales roles as evidence")
    ap.add_argument("--second-opinion", action="store_true",
                    help="score borderline leads again with the second model; disagreement -> review")
    ap.add_argument("--split", choices=["dev", "test"],
                    help="score only one half of data/split.csv (run test once; the real companies in it already shaped some rules, so it is held out from tuning, not a clean test)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    scorer = score_with_second_opinion if args.second_opinion else score_lead
    runs = max(1, args.runs)
    lead_file = DATA / args.file

    icp_file = DATA / args.icp
    icp = load_icp(icp_file)
    produced_by = stamp(icp_file)
    with lead_file.open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["my_label"].strip()]
    if args.names:
        wanted = [n.strip().lower() for n in args.names.split(",")]
        rows = [r for r in rows if r["name"].lower() in wanted]
    if args.split:
        try:
            rows = in_split(rows, args.split)
        except LabelError as e:
            print(f"\n{e}")
            raise SystemExit(1)
    signal_by_name = rows_by_name(args.jobs) if args.jobs else {}
    print(f"Scoring {len(rows)} labelled leads from {lead_file.name} (ICP: {icp_file.name}) "
          f"with {PROVIDER}, "
          f"{runs} run(s) each, {args.text} text"
          + (f", {args.split} half" if args.split else "")
          + (f", sales roles from {args.jobs}" if args.jobs else "") + "...", flush=True)
    print(f"Commit {produced_by['commit']}, ICP {produced_by['icp_hash']}, "
          f"uncommitted changes: {produced_by['dirty']}\n", flush=True)

    results = []
    stopped = ""
    for i, r in enumerate(rows, 1):
        description, text_source = lead_text(r, args.text, refetch=args.refetch)
        roles = []
        if signal_row := signal_by_name.get(r["name"].strip().lower()):
            hiring = hiring_for(signal_row, icp, refetch=args.refetch)
            if not hiring.ok:
                print(f"  no job evidence for {r['name']}: {hiring.error}", flush=True)
            roles = hiring.roles
        company = Company(name=r["name"], industry=r["industry"], size=r["size"],
                          location=r["location"], description=description, sales_roles=roles)
        where = locate(icp, r["location"])
        out = {"name": r["name"], "label": r["my_label"].strip().lower(), "text_source": text_source,
               "sales_roles": len(roles), "country": where.country, "in_region": where.in_region}
        scores = []
        for _ in range(runs):
            try:
                scores.append(scorer(icp, company))
            except OllamaUnreachable as e:
                stopped = str(e)
                break
            except Exception as e:
                print(f"  {PROVIDER} failed on {r['name']}: {str(e)[:90]}", flush=True)
        if stopped:
            break
        if scores:
            verdict, votes = Counter(s.verdict for s in scores).most_common(1)[0]
            agreeing = [s for s in scores if s.verdict == verdict]
            fit = round(sum(s.fit for s in agreeing) / len(agreeing))
            out["result"] = Result(verdict, fit, _grade(out["label"], verdict), f"{votes}/{len(scores)}")
            out["detail"] = detail_of(agreeing[0])
            if args.detail and out["result"].grade != "OK":
                s = agreeing[0]
                print(f"  {PROVIDER} on {r['name']} (you: {out['label']}, got {verdict} {fit})", flush=True)
                for c in s.criteria:
                    print(f"    {c.score}/5 {c.criterion}: {c.evidence[:110]}", flush=True)
                if s.disqualifier_hit:
                    print(f"    disqualifier: {s.disqualifier_reason[:110]}", flush=True)
                for flag in s.review_flags:
                    print(f"    review rule: {flag[:110]}", flush=True)
        else:
            out["result"] = Result("error", None, "ERR", "")
            out["detail"] = {}
        shown = out["result"]
        print(f"[{i}/{len(rows)}] {r['name']}: {PROVIDER} {shown.verdict}"
              + (f" ({shown.votes})" if runs > 1 else ""), flush=True)
        results.append(out)

    print(f"\n{'Company':26} {'You':11} {'In region':9} | {PROVIDER.capitalize():22}")
    for o in results:
        v, fit, g, _ = o["result"]
        cell = f" | {v} {fit if fit is not None else '-':>3} {g}".ljust(25)
        print(f"{o['name'][:26]:26} {o['label']:11} {o['in_region']:9}{cell}")

    print()
    grades = [o["result"].grade for o in results]
    print(f"{PROVIDER:7} OK {grades.count('OK')}  near {grades.count('near')}  "
          f"MISS {grades.count('MISS')}  errors {grades.count('ERR')}  (of {len(results)})")
    outside = [f"{o['name']} ({o['country']})" for o in results if o["in_region"] == "no"]
    print(f"Outside the ICP region (hidden by the region filter): {', '.join(outside) or 'none'}")

    out_path = result_path(lead_file, icp_file, args.text, args.jobs, args.second_opinion,
                           args.split, args.names, bool(stopped))
    if results:
        write_results(out_path, results, produced_by, runs)
        print(f"\nSaved {out_path}")
    if stopped:
        print(f"\nStopped after {len(results)} of {len(rows)} leads: {stopped}\n"
              f"The full results file for this set was not touched. Start Ollama and run again.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
