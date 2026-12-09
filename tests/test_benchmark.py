"""The benchmark arithmetic, on small hand-made results. No model."""

from agent import benchmark
from agent.benchmark import Pair


PAIRS = [Pair("qualify", "qualify"), Pair("qualify", "review"), Pair("review", "qualify"),
         Pair("disqualify", "review"), Pair("disqualify", "disqualify"), Pair("review", "disqualify")]


def test_worth_a_reps_time_counts_review_and_qualify_as_yes():
    r = benchmark.rates(PAIRS, {"qualify", "review"})
    assert (r.tp, r.fp, r.fn, r.tn) == (3, 1, 1, 1)
    assert (r.precision, r.recall) == (0.75, 0.75)


def test_qualify_alone():
    r = benchmark.rates(PAIRS, {"qualify"})
    assert (r.tp, r.fp, r.fn, r.tn) == (1, 1, 1, 3)


def test_confusion_rows_are_labels_and_columns_are_verdicts():
    table = benchmark.confusion(PAIRS)
    assert table["disqualify"] == {"qualify": 0, "review": 1, "disqualify": 1}
    assert sum(sum(row.values()) for row in table.values()) == len(PAIRS)


def test_no_positives_gives_zero_not_a_crash():
    r = benchmark.rates([Pair("disqualify", "disqualify")], {"qualify"})
    assert (r.precision, r.recall) == (0.0, 0.0)


def test_rows_without_a_label_or_a_verdict_are_skipped(tmp_path):
    path = tmp_path / "results.csv"
    path.write_text("name,my_label,ollama_verdict\nA,qualify,review\nB,,qualify\nC,review,\nD,maybe,qualify\n",
                    encoding="utf-8")
    assert benchmark.read_pairs(path) == [Pair("qualify", "review")]


def test_labelled_leads_the_run_failed_on_are_named_not_dropped_quietly(tmp_path):
    path = tmp_path / "results.csv"
    path.write_text("name,my_label,ollama_verdict,ollama_votes\nA,qualify,review,1/1\nB,review,error,\n"
                    "C,,error,\n", encoding="utf-8")
    now = {"commit": "abc1234", "dirty": "false", "icp_hash": "aaaaaaaaaaaa", "scored_at": "2026-12-08"}
    notes = benchmark.file_notes(path, now)
    assert any("1 labelled lead(s) have no verdict" in note and note.endswith(": B.") for note in notes)
    assert len(benchmark.read_pairs(path)) == 1


def test_a_file_written_before_runs_were_recorded_is_never_called_short():
    assert benchmark.short_of_runs([{"name": "A", "ollama_votes": "2/2"}]) == []


def test_the_saved_human_results_all_read():
    sizes = {title: sum(len(benchmark.read_pairs(benchmark.DATA / n)) for n in names)
             for title, names in benchmark.GROUPS.items()}
    assert sizes == {"50 real companies, labelled blind": 50, "10 real companies": 10,
                     "47 made-up companies": 47}


def run(monkeypatch, capsys, *args):
    monkeypatch.setattr("sys.argv", ["benchmark", *args])
    monkeypatch.setattr("sys.stdout.reconfigure", lambda **kw: None, raising=False)
    benchmark.main()
    return capsys.readouterr().out


def test_the_default_report_never_sums_real_and_made_up_companies(monkeypatch, capsys):
    out = run(monkeypatch, capsys)
    assert [line for line in out.splitlines() if line.startswith("## ")] == [f"## {t}" for t in benchmark.GROUPS]
    assert "All together" not in out
    assert "47 leads." in out and "57 leads." not in out


def test_a_total_is_only_printed_for_files_of_one_kind(monkeypatch, capsys):
    real, made_up = benchmark.GROUPS["10 real companies"], benchmark.GROUPS["47 made-up companies"]
    mixed = run(monkeypatch, capsys, "--files", f"{real[0]},{made_up[0]}")
    assert f"## {real[0]}" in mixed and "All together" not in mixed
    out = run(monkeypatch, capsys, "--files", ",".join(made_up))
    assert "All together" in out
    assert all(f"## {name}" in out for name in made_up)


def test_qualify_with_nobody_labelled_qualify_is_not_measurable_rather_than_zero():
    pairs = [Pair("review", "qualify"), Pair("disqualify", "disqualify")]
    assert benchmark.shares(benchmark.rates(pairs, {"qualify"})) == ("not measurable", "not measurable")
    assert "| Qualify | not measurable | not measurable | 1 | 0 |" in benchmark.report(pairs)


def test_a_scorer_that_never_says_yes_has_recall_zero_and_no_precision():
    r = benchmark.rates([Pair("qualify", "review")], {"qualify"})
    assert benchmark.shares(r) == ("not measurable", "0%")


RESULTS = ("name,my_label,ollama_verdict\n"
           "Acme,qualify,qualify\nBolt,review,qualify\nCove,disqualify,disqualify\n")


def test_a_split_keeps_only_its_own_half(tmp_path, monkeypatch):
    path = tmp_path / "results.csv"
    path.write_text(RESULTS, encoding="utf-8")
    monkeypatch.setattr(benchmark, "load_split", lambda: {"acme": "dev", "bolt": "test", "cove": "dev"})
    assert benchmark.read_pairs(path, split="test") == [Pair("review", "qualify")]
    assert benchmark.read_pairs(path, split="dev") == [Pair("qualify", "qualify"),
                                                      Pair("disqualify", "disqualify")]
    assert len(benchmark.read_pairs(path)) == 3


def test_a_company_in_no_split_is_in_neither_half(tmp_path, monkeypatch):
    path = tmp_path / "results.csv"
    path.write_text(RESULTS, encoding="utf-8")
    monkeypatch.setattr(benchmark, "load_split", lambda: {"acme": "dev"})
    assert benchmark.read_pairs(path, split="dev") == [Pair("qualify", "qualify")]
    assert benchmark.read_pairs(path, split="test") == []
