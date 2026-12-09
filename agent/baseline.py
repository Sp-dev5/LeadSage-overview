"""
Two baselines that use no model, to show what the model adds.

headcount: under the ICP's minimum headcount is disqualify, anything else is review. It never
says qualify.

keyword: the scorer's own maths, gates, fact rules and cut-offs, with the model's reading replaced
by word matching on the industry column and the website text. Buyer and pain words come from the
ICP; the words for the general facts are the fixed list below, written before the first run.

Nothing here calls a model or touches the network: website text comes from the cache the scorer
filled, and a company with no cached page is read from its typed description.

Run it:  python -m agent.baseline
Writes data/eval_results_<file>_baseline_<name>.csv in the scorer's result format, so
agent.benchmark reads it too. The `ollama_` column names are kept for that reason only.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

from agent import benchmark
from agent import score_lead as scoring
from agent.evaluate import Result, _grade, write_results
from agent.fetch import MAX_CHARS, Page, slug
from agent.provenance import stamp

DATA = Path(__file__).resolve().parent.parent / "data"
PAGES = DATA / "pages"
SCORER_RESULTS = "eval_results_blind_leads_fetched_jobs_second_ollama.csv"
BASELINES = ("headcount", "keyword")

SOFTWARE = ("software", "saas", "platform", "app")
MARKETPLACE = ("marketplace",)
SERVICES = ("services", "agency", "consulting")
BUSINESSES = ("business", "businesses", "b2b", "teams", "companies", "enterprise", "enterprises")
CONSUMERS = ("consumer", "consumers")
SELF_SERVE = ("self-serve", "self serve")
SALES_TOOLS = ("prospecting", "sales intelligence", "lead generation")
NON_PROFIT = ("non-profit", "nonprofit")
SALES_TEAM = ("sales team",)
SMALL_WORDS = frozenset("a an and are by for from in is it its of on or our out the their to we with".split())


def has_any(text: str, phrases) -> bool:
    """Whether any of the phrases is in the text as whole words."""
    low = text.lower()
    return any(re.search(rf"(?<![a-z0-9]){re.escape(p.lower())}(?![a-z0-9])", low) for p in phrases)


def content_words(text: str) -> list[str]:
    """The words of an ICP sentence worth searching for."""
    return [w for w in re.findall(r"[a-z0-9-]+", text.lower()) if w not in SMALL_WORDS]


def headcount_verdict(icp: scoring.ICP, size: str) -> str:
    """disqualify when the stated headcount is under the ICP's minimum (both ends, for a range),
    otherwise review."""
    bounds = scoring._headcount_bounds(size)
    return "disqualify" if bounds and bounds[1] < icp.settings.min_headcount else "review"


def read_facts(icp: scoring.ICP, text: str) -> dict[str, str]:
    """The facts the rules need, read by word matching."""
    offering = ("own_software" if has_any(text, SOFTWARE) else "marketplace" if has_any(text, MARKETPLACE)
                else "services" if has_any(text, SERVICES) else "unknown")
    business, consumer = has_any(text, BUSINESSES), has_any(text, CONSUMERS)
    customers = "mixed" if business and consumer else "businesses" if business else \
        "consumers" if consumer else "unknown"
    motion = ("no_sales" if has_any(text, SELF_SERVE)
              else "sales_team_unclear" if has_any(text, [*SALES_TEAM, *icp.sales_roles.titles])
              else "unknown")
    return {"what_they_sell": "", "offering": offering, "customers": customers, "sales_motion": motion,
            "sells_sales_tools": "yes" if has_any(text, SALES_TOOLS) else "no",
            "non_profit_or_government": "yes" if has_any(text, NON_PROFIT) else "no"}


def keyword_score(icp: scoring.ICP, size: str, text: str) -> tuple[str, int, dict]:
    """Verdict, fit and the detail behind them. The steps after the reading are the scorer's."""
    s = icp.settings
    headcount = scoring._headcount_bounds(size)
    facts = read_facts(icp, text)
    words = {"buyer persona fit": content_words(icp.buyer_persona),
             "pain match": content_words(icp.pain_solved)}
    found = {name for name, wanted in words.items() if has_any(text, wanted)}
    judged = [scoring.CriterionScore(criterion=name, score=5 if name in found else s.unknown_score,
                                     evidence="word match") for name in words]
    criteria = scoring._merge_criteria([scoring._industry_criterion(icp, facts),
                                        scoring._size_criterion(icp, headcount)], judged)
    disqualified, flags = scoring._apply_rules(icp, facts)
    fit = scoring._fit_from_criteria(criteria, bool(disqualified or scoring._size_fail(icp, headcount)), icp)
    verdict = scoring._verdict(fit, bool(disqualified), s)
    if verdict == "qualify" and (flags or scoring._missing_evidence(icp, found)
                                 or scoring._size_blocks_qualify(icp, headcount)):
        verdict = "review"
    detail = {"criteria": {c.criterion: c.score for c in criteria}, "facts": facts,
              "disqualifier": "; ".join(disqualified), "review_flags": "; ".join(flags)}
    return verdict, fit, detail


def cached_text(row: dict, pages: Path = PAGES) -> tuple[str, str]:
    """The website text already saved for this company, else its typed description. Never fetches."""
    saved = pages / f"{slug(row['name'])}.json"
    if (row.get("url") or "").strip() and saved.exists():
        page = Page.model_validate_json(saved.read_text(encoding="utf-8"))
        if page.ok:
            return page.text, "fetched"
    return (row.get("description") or "")[:MAX_CHARS], "typed"


def run(name: str, rows: list[dict], icp: scoring.ICP, pages: Path = PAGES) -> list[dict]:
    """One baseline over the labelled rows, in the shape evaluate.write_results takes."""
    results = []
    for r in rows:
        label = r["my_label"].strip().lower()
        where = scoring.locate(icp, r.get("location", ""))
        if name == "headcount":
            verdict, fit, detail, source = headcount_verdict(icp, r.get("size", "")), "", {}, "size column"
        else:
            text, source = cached_text(r, pages)
            verdict, fit, detail = keyword_score(icp, r.get("size", ""), f"{r.get('industry', '')}\n{text}")
        results.append({"name": r["name"], "label": label, "text_source": source, "sales_roles": 0,
                        "country": where.country, "in_region": where.in_region,
                        "result": Result(verdict, fit, _grade(label, verdict), ""), "detail": detail})
    return results


def summary(pairs: list[benchmark.Pair]) -> str:
    """Exact match and the worth-a-rep's-time pair, with counts."""
    worth = benchmark.rates(pairs, {"qualify", "review"})
    precision, recall = benchmark.shares(worth)
    return (f"| {benchmark.exact(pairs)} of {len(pairs)} | {precision} ({worth.tp} of {worth.tp + worth.fp}) "
            f"| {recall} ({worth.tp} of {worth.tp + worth.fn}) |")


def comparison(files: dict[str, Path], original: dict[str, str]) -> list[str]:
    """The table over the current labels, then the same over the labels before any were changed."""
    lines = []
    for title, labels in (("Current labels", {}), ("Labels before any were changed", original)):
        lines += [title, "", "| | Exact match | Precision | Recall |", "|---|---|---|---|"]
        for name, path in files.items():
            rows = benchmark._read(path)
            pairs = [benchmark.Pair(labels.get(r["name"], r["my_label"]), r["ollama_verdict"]) for r in rows
                     if r["my_label"] in benchmark.VERDICTS and r["ollama_verdict"] in benchmark.VERDICTS]
            lines.append(f"| {name} {summary(pairs)}")
        lines.append("")
    return lines


def main() -> None:
    ap = argparse.ArgumentParser(description="Score the labelled companies without a model.")
    ap.add_argument("--file", default="blind_leads.csv", help="lead CSV in data/ (default: blind_leads.csv)")
    ap.add_argument("--icp", default="icp.json", help="ICP JSON in data/ (default: icp.json)")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    icp_file = DATA / args.icp
    icp = scoring.load_icp(icp_file)
    produced_by = stamp(icp_file)
    lead_file = DATA / args.file
    with lead_file.open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["my_label"].strip()]
    tag = "" if icp_file.name == "icp.json" else f"_{icp_file.stem}"
    files = {}
    for name in BASELINES:
        results = run(name, rows, icp)
        files[name] = DATA / f"eval_results_{lead_file.stem}{tag}_baseline_{name}.csv"
        write_results(files[name], results, produced_by)
        sources = [r["text_source"] for r in results]
        print(f"Saved {files[name].name}: " + ", ".join(f"{sources.count(s)} {s}" for s in sorted(set(sources))))
    if args.file == "blind_leads.csv" and not tag:
        files["full scorer"] = DATA / SCORER_RESULTS
    original = {r["name"]: r["label_before_phase2"].strip() for r in rows
                if (r.get("label_before_phase2") or "").strip()}
    print("\n" + "\n".join(comparison(files, original)))


if __name__ == "__main__":
    main()
