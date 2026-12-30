"""Tests for spec-kit adoptions: clarification gates, [P] parallel markers, waves."""

from __future__ import annotations

import pytest

from runtime.spec.engine import SpecEngine
from runtime.spec.models import SpecPhase, Task, has_unresolved_markers


def _engine(tmp_path) -> SpecEngine:
    specs_dir = tmp_path / "specs"
    specs_dir.mkdir(parents=True, exist_ok=True)
    return SpecEngine(specs_dir)


def _spec_with_requirement(engine: SpecEngine, description: str = "Build the thing"):
    spec = engine.init_spec("s1", "Title")
    engine.add_requirement("s1", description, priority="must")
    return spec


def _advance_to_tasks(engine: SpecEngine, spec_id: str = "s1") -> None:
    engine.advance(spec_id)  # specify -> plan
    engine.set_plan(spec_id, {"steps": ["do it"]})
    engine.advance(spec_id)  # plan -> tasks


# -- marker detection ------------------------------------------------------------


def test_marker_detection_matrix() -> None:
    assert has_unresolved_markers("wait [NEEDS CLARIFICATION: which one] here")
    assert has_unresolved_markers("NEEDS CLARIFICATION needed")
    assert has_unresolved_markers("value is TBD")
    assert has_unresolved_markers("really ??")
    assert not has_unresolved_markers("what??")  # glued punctuation is prose
    assert not has_unresolved_markers("TBDX is a codename")
    assert not has_unresolved_markers("a clean sentence")


# -- clarification phase gate ------------------------------------------------------


def test_unresolved_requirement_blocks_advance(tmp_path) -> None:
    engine = _engine(tmp_path)
    _spec_with_requirement(engine, "Support [NEEDS CLARIFICATION: which formats] import")
    with pytest.raises(ValueError, match="nresolved clarifications"):
        engine.advance("s1")


def test_unresolved_description_blocks_advance(tmp_path) -> None:
    engine = _engine(tmp_path)
    engine.init_spec("s1", "Title")
    engine.add_requirement("s1", "clean requirement")
    # Reload: init_spec and add_requirement operate on separate instances,
    # so mutating the init handle would drop the requirement on save.
    spec = engine.load_spec("s1")
    assert spec is not None
    spec.description = "the goal is TBD"
    engine._save(spec)
    with pytest.raises(ValueError, match="nresolved clarifications"):
        engine.advance("s1")


def test_unresolved_user_story_blocks_advance(tmp_path) -> None:
    engine = _engine(tmp_path)
    engine.init_spec("s1", "Title")
    engine.add_requirement("s1", "clean requirement", user_story="As a ?? user")
    with pytest.raises(ValueError, match="nresolved clarifications"):
        engine.advance("s1")


def test_resolved_spec_advances_normally(tmp_path) -> None:
    engine = _engine(tmp_path)
    _spec_with_requirement(engine)
    spec = engine.advance("s1")
    assert spec.phase == SpecPhase.PLAN


# -- parallel flag ------------------------------------------------------------------


def test_task_marker_prefix_sets_parallel() -> None:
    task = Task(id="T1", description="[P] migrate the users table")
    assert task.parallel is True


def test_task_marker_case_insensitive_and_stripped() -> None:
    task = Task(id="T1", description="  [p] lowercase marker")
    assert task.parallel is True


def test_task_without_marker_stays_serial() -> None:
    task = Task(id="T1", description="ordinary work")
    assert task.parallel is False


def test_explicit_parallel_param(tmp_path) -> None:
    engine = _engine(tmp_path)
    _spec_with_requirement(engine)
    _advance_to_tasks(engine)
    task = engine.add_task("s1", "no marker but flagged", parallel=True)
    assert task.parallel is True


def test_parallel_serialization_roundtrip(tmp_path) -> None:
    engine = _engine(tmp_path)
    _spec_with_requirement(engine)
    _advance_to_tasks(engine)
    engine.add_task("s1", "[P] marked work")
    spec = engine.load_spec("s1")
    assert spec is not None
    assert spec.tasks[0].parallel is True


def test_legacy_task_without_field_loads_serial(tmp_path) -> None:
    engine = _engine(tmp_path)
    _spec_with_requirement(engine)
    _advance_to_tasks(engine)
    engine.add_task("s1", "legacy plain task")
    # Strip the parallel key from disk state and reload: backward compat.
    import json

    path = tmp_path / "specs" / "s1.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["tasks"][0]["parallel"]
    path.write_text(json.dumps(data), encoding="utf-8")
    spec = engine.load_spec("s1")
    assert spec is not None
    assert spec.tasks[0].parallel is False


# -- parallel dependency validation -----------------------------------------------


def test_parallel_depending_on_parallel_blocks_advance(tmp_path) -> None:
    engine = _engine(tmp_path)
    _spec_with_requirement(engine)
    _advance_to_tasks(engine)
    first = engine.add_task("s1", "[P] first parallel")
    engine.add_task("s1", "[P] second parallel", depends_on=[first.id])
    spec = engine.load_spec("s1")
    assert spec is not None
    from runtime.spec.engine import _SpecValidator

    reason = _SpecValidator.phase_gate(spec)
    assert reason is not None and "Parallel dependency conflicts" in reason


def test_parallel_depending_on_serial_is_fine(tmp_path) -> None:
    engine = _engine(tmp_path)
    _spec_with_requirement(engine)
    _advance_to_tasks(engine)
    serial = engine.add_task("s1", "serial setup")
    engine.add_task("s1", "[P] parallel after setup", depends_on=[serial.id])
    spec = engine.load_spec("s1")
    assert spec is not None
    from runtime.spec.engine import _SpecValidator

    assert _SpecValidator.phase_gate(spec) is None


# -- execution waves ------------------------------------------------------------------


def test_execution_waves_respect_dependencies(tmp_path) -> None:
    engine = _engine(tmp_path)
    _spec_with_requirement(engine)
    _advance_to_tasks(engine)
    setup = engine.add_task("s1", "setup")
    pa = engine.add_task("s1", "[P] parallel a", depends_on=[setup.id])
    pb = engine.add_task("s1", "[P] parallel b", depends_on=[setup.id])
    engine.add_task("s1", "final serial", depends_on=[pa.id, pb.id])
    waves = engine.execution_waves("s1")
    assert len(waves) == 3
    assert waves[0]["serial_tasks"] == [setup.id]
    assert waves[0]["parallel_tasks"] == []
    assert sorted(waves[1]["parallel_tasks"]) == sorted([pa.id, pb.id])
    assert waves[1]["serial_tasks"] == []
    assert waves[2]["parallel_tasks"] == []


def test_execution_waves_unknown_spec_raises(tmp_path) -> None:
    engine = _engine(tmp_path)
    with pytest.raises(ValueError, match="Spec not found"):
        engine.execution_waves("ghost")


def test_execution_waves_unknown_dependency_raises(tmp_path) -> None:
    engine = _engine(tmp_path)
    _spec_with_requirement(engine)
    _advance_to_tasks(engine)
    engine.add_task("s1", "broken dep", depends_on=["TASK-999"])
    with pytest.raises(ValueError, match="Unknown task dependencies"):
        engine.execution_waves("s1")


def test_execution_waves_cycle_raises(tmp_path) -> None:
    engine = _engine(tmp_path)
    _spec_with_requirement(engine)
    _advance_to_tasks(engine)
    a = engine.add_task("s1", "task a")
    b = engine.add_task("s1", "task b", depends_on=[a.id])
    # Hand-craft the cycle on disk: the API cannot express it.
    spec = engine.load_spec("s1")
    assert spec is not None
    spec.tasks[0].depends_on = [b.id]
    engine._save(spec)
    with pytest.raises(ValueError, match="Dependency cycle"):
        engine.execution_waves("s1")


def test_execution_waves_empty_tasks(tmp_path) -> None:
    engine = _engine(tmp_path)
    _spec_with_requirement(engine)
    _advance_to_tasks(engine)
    assert engine.execution_waves("s1") == []
