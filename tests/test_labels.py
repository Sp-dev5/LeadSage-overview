"""Label intake, labeller agreement and the dev/test split. No model, no network."""

import ast
import csv
from pathlib import Path

import pytest

from agent import labels
from agent.labels import LabelError

COLUMNS = ["name", "industry", "size", "location", "url", "description", "my_label", "why"]


def write(path: Path, rows: list[dict], columns: list[str] = None) -> Path:
    labels.write_rows(path, rows, columns or COLUMNS)
    return path


def row(name: str, label: str = "", why: str = "") -> dict:
    return {"name": name, "industry": "B2B", "size": "120", "location": "India", "url": "",
            "description": "Payroll.", "my_label": label, "why": why}


def read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture
def target(tmp_path):
    return write(tmp_path / "blind_leads.csv",
                 [row("Acme", "review", "model said so"), row("Bolt", "disqualify"), row("Cove", "qualify")])


@pytest.fixture
def sheet(tmp_path):
    return write(tmp_path / "sheet.csv",
                 [row("Acme", "qualify", "hiring AEs"), row("Bolt", "review"), row("Cove", "qualify")])


def test_hand_labels_land_in_my_label_and_the_old_ones_move_aside(target, sheet):
    lines = labels.merge(target, sheet)
    rows = read(target)
    assert [r["name"] for r in rows] == ["Acme", "Bolt", "Cove"]
    assert [r["my_label"] for r in rows] == ["qualify", "review", "qualify"]
    assert [r["model_label"] for r in rows] == ["review", "disqualify", "qualify"]
    assert rows[0]["why"] == "hiring AEs" and rows[0]["model_why"] == "model said so"
    assert any("Moved 3 existing label(s)" in line for line in lines)


def test_a_name_the_target_does_not_have_writes_nothing(target, tmp_path):
    sheet = write(tmp_path / "sheet.csv", [row("Acme", "qualify"), row("Ghost", "review")])
    before = target.read_text(encoding="utf-8")
    with pytest.raises(LabelError, match="Ghost is not in the target file"):
        labels.merge(target, sheet)
    assert target.read_text(encoding="utf-8") == before


def test_a_repeated_name_writes_nothing(target, tmp_path):
    sheet = write(tmp_path / "sheet.csv", [row("Acme", "qualify"), row("Acme", "review")])
    with pytest.raises(LabelError, match="appears twice"):
        labels.merge(target, sheet)


def test_a_label_that_is_not_a_verdict_writes_nothing(target, tmp_path):
    sheet = write(tmp_path / "sheet.csv", [row("Acme", "maybe")])
    with pytest.raises(LabelError, match="not one of qualify, review, disqualify"):
        labels.merge(target, sheet)


def test_a_missing_label_writes_nothing(target, tmp_path):
    sheet = write(tmp_path / "sheet.csv", [row("Acme", ""), row("Bolt", "review")])
    with pytest.raises(LabelError, match="Acme has no label"):
        labels.merge(target, sheet)


def test_every_problem_is_listed_in_one_go(target, tmp_path):
    sheet = write(tmp_path / "sheet.csv", [row("Ghost", "qualify"), row("Bolt", "maybe")])
    with pytest.raises(LabelError) as caught:
        labels.merge(target, sheet)
    assert "Ghost is not in the target file" in str(caught.value)
    assert "Bolt has 'maybe'" in str(caught.value)


@pytest.mark.parametrize("name", labels.MADE_UP)
def test_the_made_up_sets_are_never_relabelled_here(tmp_path, sheet, name):
    made_up = write(tmp_path / name, [row("Acme", "review")])
    with pytest.raises(LabelError, match="made-up companies"):
        labels.merge(made_up, sheet)


def test_setting_labels_aside_twice_is_refused(target, sheet):
    labels.merge(target, sheet)
    again = write(target.parent / "again.csv", [row("Acme", "review")])
    with pytest.raises(LabelError, match="already holds"):
        labels.merge(target, again)


def test_a_second_labeller_goes_in_its_own_column(target, tmp_path):
    friend = write(tmp_path / "friend.csv", [row("Acme", "disqualify", "too small")])
    labels.merge(target, friend, column="second_label")
    rows = read(target)
    assert rows[0]["second_label"] == "disqualify" and rows[0]["second_label_why"] == "too small"
    assert rows[0]["my_label"] == "review"
    assert "model_label" not in rows[0]


def test_an_empty_sheet_writes_nothing(target, tmp_path):
    with pytest.raises(LabelError, match="has no rows"):
        labels.merge(target, write(tmp_path / "sheet.csv", []))


def test_agreement_counts_only_rows_labelled_by_both():
    rows = [{"name": "A", "my_label": "qualify", "model_label": "qualify"},
            {"name": "B", "my_label": "review", "model_label": "qualify"},
            {"name": "C", "my_label": "qualify", "model_label": ""},
            {"name": "D", "my_label": "disqualify", "model_label": "disqualify"}]
    table, differences = labels.compare(rows, "my_label", "model_label")
    assert sum(sum(r.values()) for r in table.values()) == 3
    assert differences == [("B", "review", "qualify")]
    lines = labels.agreement_lines(rows, "my_label", "model_label")
    assert lines[0] == "3 compared. Agree on 2 (67%)."
    assert "  B: my_label review, model_label qualify" in lines


def test_agreement_says_so_when_nothing_is_comparable():
    rows = [{"name": "A", "my_label": "qualify", "model_label": ""}]
    assert labels.agreement_lines(rows, "my_label", "model_label") == [
        "No company has a label in both my_label and model_label."]


SPLIT_ROWS = [row(f"Co{i}", ["qualify", "review", "disqualify"][i % 3]) for i in range(30)]


def test_exactly_a_third_of_the_companies_are_the_test_half():
    chosen = labels.make_split(SPLIT_ROWS)
    assert len(chosen) == 30
    assert sum(side == "test" for side in chosen.values()) == 9


def test_each_verdict_is_divided_the_same_way_so_both_halves_hold_the_same_mix():
    chosen = labels.make_split(SPLIT_ROWS)
    for verdict in labels.VERDICTS:
        names = [r["name"] for r in SPLIT_ROWS if r["my_label"] == verdict]
        assert sum(chosen[n] == "test" for n in names) == round(len(names) / labels.TEST_IN_EVERY), verdict


def test_the_rarest_label_is_not_swallowed_by_the_sealed_half():
    rows = [row(f"Co{i}", "review") for i in range(40)] + [row(f"Q{i}", "qualify") for i in range(9)]
    chosen = labels.make_split(rows)
    qualifies = [n for n in chosen if n.startswith("Q")]
    assert sum(chosen[n] == "test" for n in qualifies) == 3
    assert sum(chosen[n] == "dev" for n in qualifies) == 6


def test_the_same_names_always_divide_the_same_way():
    assert labels.make_split(SPLIT_ROWS) == labels.make_split(list(reversed(SPLIT_ROWS)))


def test_a_company_named_in_two_files_is_placed_once():
    chosen = labels.make_split([row("Acme", "qualify"), row("Acme", "qualify"), row("Bolt", "review")])
    assert sorted(chosen) == ["Acme", "Bolt"]


def test_rows_without_a_real_label_are_not_in_the_split():
    chosen = labels.make_split([row("Acme", "qualify"), row("Bolt", ""), row("Cove", "maybe")])
    assert list(chosen) == ["Acme"]


def test_a_company_listed_again_without_a_label_keeps_the_label_it_has():
    rows = [row("Acme", "qualify"), {"name": "Acme", "my_label": ""}, row("Bolt", "review")]
    assignment = labels.make_split(rows)
    lines = labels._split_summary(assignment, rows, "my_label")
    counted = sum(int(cell) for line in lines[4:] for cell in line.split("|") if cell.strip().isdigit())
    assert counted == len(assignment) == 2


def test_the_split_is_written_once_and_never_rewritten(tmp_path):
    path = tmp_path / "split.csv"
    labels.write_split({"Acme": "dev", "Bolt": "test"}, path)
    assert labels.load_split(path) == {"acme": "dev", "bolt": "test"}
    with pytest.raises(LabelError, match="never rewritten"):
        labels.write_split({"Acme": "test", "Bolt": "dev"}, path)
    assert labels.load_split(path) == {"acme": "dev", "bolt": "test"}


def test_regenerating_the_split_after_deleting_it_gives_the_same_file(tmp_path):
    path = tmp_path / "split.csv"
    labels.write_split(labels.make_split(SPLIT_ROWS), path)
    first = path.read_bytes()
    path.unlink()
    labels.write_split(labels.make_split(SPLIT_ROWS), path)
    assert path.read_bytes() == first


def test_the_split_refuses_labels_a_model_wrote_until_they_are_relabelled(tmp_path):
    model = write(tmp_path / "test_leads.csv", [row("Acme", "qualify"), row("Bolt", "review")])
    human = write(tmp_path / "blind_leads.csv", [row("Cove", "disqualify")])
    with pytest.raises(LabelError, match="test_leads.csv still holds labels a model wrote"):
        labels.check_split_inputs([human, model])
    relabelled = [dict(row("Acme", "review"), model_label="qualify"), dict(row("Bolt", "review"), model_label="review")]
    write(model, relabelled, COLUMNS + ["model_label"])
    labels.check_split_inputs([human, model])
    assert labels.still_model_labelled([human]) == []


def test_the_split_leaves_test_leads_out_and_says_so(tmp_path, monkeypatch, capsys):
    write(tmp_path / "blind_leads.csv", [row("Cove", "disqualify"), row("Dune", "review"), row("Dovetail", "qualify")])
    write(tmp_path / "test_leads.csv", [row("Acme", "qualify"), row("Bolt", "review")])
    monkeypatch.setattr(labels, "DATA", tmp_path)
    monkeypatch.setattr("sys.argv", ["labels", "--split", "--dry-run"])
    labels.main()
    out = capsys.readouterr().out
    assert "3 companies" in out
    assert "excluded: test_leads.csv (model-written labels)" in out
    assert f"kept in dev: Dovetail ({labels.SEEN['Dovetail']})" in out
    assert "Not writable yet" not in out
    assert [p.name for p in labels.labelled_files(tmp_path)] == ["blind_leads.csv"]


def test_model_written_labels_never_reach_the_real_split():
    paths = labels.labelled_files()
    assert "test_leads.csv" not in [p.name for p in paths]
    labels.check_split_inputs(paths)


def test_a_seen_company_goes_to_dev_and_an_unseen_one_takes_its_test_place():
    before = labels.make_split(SPLIT_ROWS, seen={})
    seen = {name: "decided on it" for name, side in before.items() if side == "test"}
    after = labels.make_split(SPLIT_ROWS, seen=seen)
    assert all(after[name] == "dev" for name in seen)
    for verdict in labels.VERDICTS:
        names = [r["name"] for r in SPLIT_ROWS if r["my_label"] == verdict]
        assert sum(after[n] == "test" for n in names) == sum(before[n] == "test" for n in names), verdict


def test_a_verdict_with_too_few_unseen_companies_gets_a_smaller_test_share():
    rows = [row(f"Q{i}", "qualify") for i in range(3)] + [row(f"R{i}", "review") for i in range(6)]
    chosen = labels.make_split(rows, seen={"Q0": "x", "q1": "x", "Q2": "x"})
    assert [n for n, side in chosen.items() if side == "test" and n.startswith("Q")] == []
    assert sum(side == "test" for n, side in chosen.items() if n.startswith("R")) == 2


def test_the_seen_lines_name_only_companies_in_the_pool():
    rows = [row("Dovetail", "qualify"), row("Cove", "review")]
    assert labels.kept_in_dev_lines(rows, {"Dovetail": "decided on it", "Ghost": "x"}) == [
        "kept in dev: Dovetail (decided on it)"]


def real_pool() -> list[dict]:
    rows = []
    for path in labels.labelled_files():
        found, _ = labels.read_rows(path)
        rows += found
    return rows


def test_every_seen_name_matches_a_company_in_the_real_pool():
    pool = {r["name"].lower() for r in real_pool() if r.get("my_label")}
    assert [name for name in labels.SEEN if name.lower() not in pool] == []


def test_no_seen_company_is_in_the_real_test_half():
    chosen = labels.make_split(real_pool())
    assert [name for name in labels.SEEN if chosen.get(name) != "dev"] == []


def test_an_empty_split_is_refused(tmp_path):
    with pytest.raises(LabelError, match="No labelled company"):
        labels.write_split({}, tmp_path / "split.csv")


def test_the_two_halves_together_are_the_whole_set(tmp_path):
    path = tmp_path / "split.csv"
    labels.write_split(labels.make_split(SPLIT_ROWS), path)
    dev = labels.in_split(SPLIT_ROWS, "dev", path)
    test = labels.in_split(SPLIT_ROWS, "test", path)
    assert len(dev) + len(test) == len(SPLIT_ROWS)
    assert not {r["name"] for r in dev} & {r["name"] for r in test}


def test_asking_for_a_half_before_the_split_exists_says_what_to_run(tmp_path):
    with pytest.raises(LabelError, match="--split"):
        labels.in_split(SPLIT_ROWS, "dev", tmp_path / "nothing.csv")


def test_no_split_file_means_no_split_not_a_crash(tmp_path):
    assert labels.load_split(tmp_path / "nothing.csv") == {}


def test_labels_never_reaches_a_model():
    tree = ast.parse(Path(labels.__file__).read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    modules = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert "llm" not in names and "agent.llm" not in modules and "agent.llm" not in names
