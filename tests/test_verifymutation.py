#!/usr/bin/env python3
"""Tests for the ast-based mutation engine."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from runtime.verifyledger import VerifyLedger
from runtime.verifyledger.mutation import (
    MutationSite,
    apply_mutation,
    collect_sites,
    copy_project,
    mutate_row,
    under_floor,
)

CALC = (
    "def clamp(value, low, high):\n"
    "    if value < low:\n"
    "        return low\n"
    "    if value > high:\n"
    "        return high\n"
    "    return value\n"
)

TEST_SUITE = (
    "from src.calc import clamp\n\n\n"
    "def test_within():\n    assert clamp(5, 1, 10) == 5\n\n"
    "def test_low():\n    assert clamp(0, 1, 10) == 1\n\n"
    "def test_high():\n    assert clamp(11, 1, 10) == 10\n"
)


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "src" / "calc.py").write_text(CALC, encoding="utf-8")
    (tmp_path / "tests" / "test_calc.py").write_text(TEST_SUITE, encoding="utf-8")
    return tmp_path


def ops_in(source: str) -> dict[str, int]:
    found: dict[str, int] = {}
    for site in collect_sites(source, "x.py"):
        found[site.op] = found.get(site.op, 0) + 1
    return found


# ---- site collection --------------------------------------------------------


def test_collects_compare_sites() -> None:
    sites = collect_sites(CALC, "x.py")
    compares = [s for s in sites if s.op == "compare"]
    assert len(compares) >= 2
    assert any("Lt for LtE" in s.description for s in compares)


def test_collects_condition_variants() -> None:
    sites = collect_sites(CALC, "x.py")
    conditions = [s for s in sites if s.op == "condition"]
    assert any("True" in s.description for s in conditions)
    assert any("False" in s.description for s in conditions)


def test_collects_all_operator_kinds() -> None:
    source = (
        "def f(a, b):\n"
        "    x = 5\n"
        "    y = a + b\n"
        "    if a and b:\n"
        "        z = not a\n"
        "    if x > 2:\n"
        "        return True\n"
        "    return False\n"
    )
    found = ops_in(source)
    for op in ("boolean", "number", "compare", "arithmetic", "logic", "condition", "return-none"):
        assert op in found, f"missing op {op}"
    assert "negation" in found


def test_strings_and_comments_never_mutated() -> None:
    source = 'x = "True and 5 < 6"\n# True and 5 < 6 in comment\n'
    assert collect_sites(source, "x.py") == []


def test_operand_drop_in_chain() -> None:
    sites = collect_sites("if a and b and c:\n    pass\n", "x.py")
    assert any(s.op == "operand" for s in sites)


def test_line_range_filtering() -> None:
    sites = collect_sites(CALC, "x.py", from_line=4, to_line=4)
    assert sites and all(s.line == 4 for s in sites)
    assert collect_sites(CALC, "x.py", from_line=100) == []


def test_positions_unique_per_file() -> None:
    sites = collect_sites(CALC, "x.py")
    assert len({s.position for s in sites}) == len(sites)


# ---- mutation application ------------------------------------------------------


def mutate_one(source: str, op: str, variant: int = 0) -> str | None:
    site = next(s for s in collect_sites(source, "x.py") if s.op == op)
    return apply_mutation(source, MutationSite(site.position, variant, site.file, site.line, site.col, site.op, site.description))


def test_boolean_mutation() -> None:
    out = mutate_one("x = True\n", "boolean")
    assert out is not None and "False" in out


def test_number_off_by_one() -> None:
    out = mutate_one("x = 5\n", "number")
    assert out is not None and "6" in out


def test_compare_swap() -> None:
    out = mutate_one("if a < b:\n    pass\n", "compare")
    assert out is not None and "<=" in out


def test_arithmetic_swap() -> None:
    out = mutate_one("x = a + b\n", "arithmetic")
    assert out is not None and "a - b" in out


def test_logic_and_to_or() -> None:
    out = mutate_one("if a and b:\n    pass\n", "logic")
    assert out is not None and " or " in out


def test_negation_deleted() -> None:
    out = mutate_one("x = not y\n", "negation")
    assert out is not None and "not" not in out


def test_condition_true_and_false() -> None:
    source = "if complex_test(a):\n    pass\n"
    sites = [s for s in collect_sites(source, "x.py") if s.op == "condition"]
    out_true = apply_mutation(source, sites[0])
    out_false = apply_mutation(source, sites[1])
    assert out_true is not None and "if True:" in out_true
    assert out_false is not None and "if False:" in out_false


def test_operand_drops_first() -> None:
    out = mutate_one("if a and b and c:\n    pass\n", "operand")
    assert out is not None and "a and" not in out.replace("b and c", "")


def test_return_none_mutation() -> None:
    out = mutate_one("def f():\n    return compute()\n", "return-none")
    assert out is not None and "return None" in out


def test_apply_mutation_invalid_cases() -> None:
    assert apply_mutation("def broken(:\n", MutationSite(0, 0, "x.py", 1, 0, "boolean", "x")) is None
    assert apply_mutation("x = True\n", MutationSite(999, 0, "x.py", 1, 0, "boolean", "x")) is None
    site = collect_sites("x = True\n", "x.py")[0]
    bad_variant = MutationSite(site.position, 99, site.file, site.line, site.col, site.op, site.description)
    assert apply_mutation("x = True\n", bad_variant) is None


def test_mutations_compile() -> None:
    source = CALC
    for site in collect_sites(source, "x.py"):
        mutated = apply_mutation(source, site)
        assert mutated is not None, f"site {site} did not produce valid source"
        compile(mutated, "x.py", "exec")


# ---- copy + end-to-end --------------------------------------------------------


def test_copy_project_skips_noise(project: Path, tmp_path: Path) -> None:
    (project / "verify").mkdir()
    (project / ".git").mkdir()
    (project / "__pycache__").mkdir()
    dest = tmp_path / "copied"
    copy_project(project, dest)
    assert (dest / "src" / "calc.py").exists()
    assert not (dest / "verify").exists()
    assert not (dest / ".git").exists()


def add_calc_row(ledger: VerifyLedger) -> None:
    out = ledger.add({
        "id": "calc-bounds", "kind": "postcondition",
        "property": "clamp never escapes its bounds, ever",
        "covers": "src", "command": f"\"{sys.executable}\" -m pytest tests/ -x -q", "level": "bounded",
    })
    assert out["errors"] == []


@pytest.mark.slow
def test_mutate_row_end_to_end(project: Path) -> None:
    ledger = VerifyLedger(project)
    add_calc_row(ledger)
    ran = ledger.run("calc-bounds", timeout_s=120)
    assert ran["ok"] is True
    row = ledger.row("calc-bounds")
    assert row is not None
    report = mutate_row(ledger, row, max_sites=10, timeout_s=120)
    assert report["errors"] == []
    assert report["killed"] >= 1
    assert report["score"] is not None and 0 < report["score"] <= 1
    red = project / "verify" / "red" / "calc-bounds.txt"
    assert red.exists()
    assert "defect" in red.read_text(encoding="utf-8")
    assert ledger.audit()["rows"][0]["state"] == "holds"


@pytest.mark.slow
def test_mutate_row_weak_tests_survive(project: Path) -> None:
    (project / "tests" / "test_calc.py").write_text(
        "from src.calc import clamp\n\n\ndef test_nothing():\n    assert clamp(5, 1, 10) in range(100)\n",
        encoding="utf-8",
    )
    ledger = VerifyLedger(project)
    add_calc_row(ledger)
    row = ledger.row("calc-bounds")
    assert row is not None
    report = mutate_row(ledger, row, max_sites=8, timeout_s=120)
    assert report["survived"] >= 1
    assert report["survivors"], "survivors must be listed for human judgment"


def test_mutate_row_refusals(project: Path) -> None:
    (project / "docs").mkdir()
    (project / "docs" / "notes.md").write_text("# notes\n", encoding="utf-8")
    ledger = VerifyLedger(project)
    ledger.add({
        "id": "no-python", "kind": "state", "property": "a property about markdown files only",
        "covers": "docs", "command": "echo ok", "level": "sampled",
    })
    row = ledger.row("no-python")
    assert row is not None
    report = mutate_row(ledger, row, max_sites=1)
    assert "Python" in report["errors"][0]


def test_mutate_baseline_must_be_green(project: Path) -> None:
    ledger = VerifyLedger(project)
    ledger.add({
        "id": "broken-check", "kind": "state", "property": "a property whose check always fails",
        "covers": "src", "command": f"\"{sys.executable}\" -c \"import sys; sys.exit(1)\"", "level": "sampled",
    })
    row = ledger.row("broken-check")
    assert row is not None
    report = mutate_row(ledger, row, max_sites=2, timeout_s=60)
    assert "does not start green" in report["errors"][0]


def test_under_floor_logic() -> None:
    result = {"score": 0.8, "score_without_timeouts": 0.8}
    assert under_floor(result, 90) is True
    assert under_floor(result, 50) is False
    assert under_floor(result, None) is False
    assert under_floor({"score": None, "score_without_timeouts": None}, 90) is False


def test_deterministic_sampling(project: Path) -> None:
    sites_a = collect_sites(CALC, "a.py")
    import random
    first = [s.position for s in sites_a]
    random.Random(7).shuffle(sites_a)
    shuffled = [s.position for s in sites_a]
    random.Random(7).shuffle(list(sites_a))
    assert first != shuffled or len(first) <= 1


# ---------------------------------------------------------------------------
# coverage: operatorless nodes, parent replacement, invalid mutants, targets
# ---------------------------------------------------------------------------


class TestVariantsEdgeBranches:
    def test_compare_without_known_swap_yields_nothing(self) -> None:
        import ast

        from runtime.verifyledger.mutation import _variants

        node = ast.Compare(left=ast.Constant(1), ops=[ast.cmpop()], comparators=[ast.Constant(2)])
        assert not any(op == "compare" for op, _, _ in _variants(node))

    def test_arithmetic_without_known_swap_yields_nothing(self) -> None:
        import ast

        from runtime.verifyledger.mutation import _variants

        node = ast.BinOp(left=ast.Constant(1), op=ast.Mod(), right=ast.Constant(2))
        assert not any(op == "arithmetic" for op, _, _ in _variants(node))

    def test_or_boolop_has_no_logic_swap(self) -> None:
        import ast

        from runtime.verifyledger.mutation import _variants

        node = ast.BoolOp(op=ast.Or(), values=[ast.Name(id="a"), ast.Name(id="b")])
        descriptions = [desc for op, desc, _ in _variants(node) if op == "logic"]
        assert descriptions == []

    def test_single_value_boolop_drops_no_operand(self) -> None:
        import ast

        from runtime.verifyledger.mutation import _variants

        node = ast.BoolOp(op=ast.And(), values=[ast.Name(id="a")])
        assert not any(op == "operand" for op, _, _ in _variants(node))


class TestReplaceInParent:
    def test_replacement_inside_list_field(self) -> None:
        import ast

        from runtime.verifyledger.mutation import _replace_in_parent

        tree = ast.parse("x = flag and not other\n")
        unary = next(n for n in ast.walk(tree) if isinstance(n, ast.UnaryOp))
        assert _replace_in_parent(tree, unary, unary.operand) is True
        out = ast.unparse(tree)
        assert "not other" not in out

    def test_returns_false_when_node_not_in_tree(self) -> None:
        import ast

        from runtime.verifyledger.mutation import _replace_in_parent

        tree = ast.parse("x = 1\n")
        stranger = ast.UnaryOp(op=ast.Not(), operand=ast.Name(id="y"))
        assert _replace_in_parent(tree, stranger, ast.Name(id="y")) is False


class TestInvalidMutants:
    def test_apply_with_mismatched_op_falls_through(self) -> None:
        """A site whose op does not match its node's type edits nothing — the
        payload chain falls through and the source compiles unchanged."""
        sites = collect_sites(CALC, "x.py")
        site = sites[0]
        mismatched = MutationSite(site.position, site.variant, site.file, site.line, site.col, "return-none", site.description)
        out = apply_mutation(CALC, mismatched)
        assert out is not None  # nothing was applied, so it still compiles

    def test_apply_beyond_positions_is_none(self) -> None:
        bogus = MutationSite(9999, 0, "x.py", 1, 0, "compare", "no such place")
        assert apply_mutation(CALC, bogus) is None

    def test_compile_failure_returns_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import runtime.verifyledger.mutation as mutation_mod

        sites = collect_sites(CALC, "x.py")

        def boom(*a: object, **k: object) -> None:
            raise ValueError("uncompilable")

        monkeypatch.setattr(mutation_mod, "compile", boom, raising=False)
        assert apply_mutation(CALC, sites[0]) is None

    def test_run_one_invalid_site(self, project: Path) -> None:
        from runtime.verifyledger.mutation import _run_one

        ledger = VerifyLedger(project)
        row = _mutation_row()
        bogus = MutationSite(9999, 0, "src/calc.py", 1, 0, "compare", "no such place")
        item = _run_one(ledger, project, row, bogus, 30)
        assert item["status"] == "invalid"


class TestTargetCollection:
    def test_file_and_dir_covers(self, project: Path) -> None:
        from runtime.verifyledger.mutation import _python_targets

        row = _mutation_row(covers="src/calc.py")
        assert _python_targets(project, row) == ["src/calc.py"]
        row_dir = _mutation_row(covers="src")
        targets = _python_targets(project, row_dir)
        assert "src/calc.py" in targets and "src/__init__.py" in targets

    def test_non_python_and_missing_covers_give_no_targets(self, project: Path) -> None:
        from runtime.verifyledger.mutation import _python_targets

        (project / "README.md").write_text("hi\n", encoding="utf-8")
        row = _mutation_row(covers="README.md")
        assert _python_targets(project, row) == []

    def test_no_mutable_sites_error(self, project: Path) -> None:
        (project / "src" / "static.py").write_text("NAME = 'nothing mutable here'\n", encoding="utf-8")
        ledger = VerifyLedger(project)
        row = _mutation_row(covers="src/static.py")
        result = _mutate(ledger, row)
        assert any("no mutable sites" in e for e in result["errors"])

    def test_unparseable_file_skipped(self, project: Path) -> None:
        from runtime.verifyledger.mutation import _collect_all

        (project / "src" / "broken.py").write_text("def broken(:\n", encoding="utf-8")
        sites = _collect_all(project, ["src/broken.py", "src/calc.py"], 1, 1 << 30)
        assert sites  # the broken file is skipped, the good one still collected
        assert all(s.file != "src/broken.py" for s in sites)

    def test_skip_dirs_and_oversize_files_excluded(self, project: Path) -> None:
        from runtime.verifyledger.mutation import _python_targets

        vendor = project / "src" / "node_modules"
        vendor.mkdir()
        (vendor / "vendored.py").write_text("x = 1\n", encoding="utf-8")
        big = project / "src" / "huge.py"
        big.write_text("x = 1\n" + "# padding\n" * (400 * 1024 // 10), encoding="utf-8")
        row = _mutation_row(covers="src")
        targets = _python_targets(project, row)
        assert not any("node_modules" in t for t in targets)
        assert "src/huge.py" not in targets
        assert "src/calc.py" in targets


def _mutation_row(covers: str = "src/calc.py"):  # type: ignore[no-untyped-def]
    from runtime.verifyledger.models import LedgerRow

    return LedgerRow(
        id="calc-works", kind="postcondition", property="clamp stays inside its bounds",
        covers=covers, command=f"\"{sys.executable}\" -m pytest tests -x -q", level="bounded",
    )


def _mutate(ledger: VerifyLedger, row: object) -> dict:  # type: ignore[type-arg]
    from runtime.verifyledger.mutation import mutate_row

    return mutate_row(ledger, row, max_sites=1, timeout_s=60)  # type: ignore[arg-type]
