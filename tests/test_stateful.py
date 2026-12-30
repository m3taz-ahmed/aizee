"""Stateful property testing + failure replay (hypothesis adoption).

Hypothesis contributes two disciplines aiZee's hand-written tests cannot:

1. **Stateful testing** — instead of one scenario per test, a rule-based
   machine executes random interleavings of operations and checks system
   invariants after every step. Ordering bugs (approve-then-clear,
   delete-then-restore) hide in the interleavings nobody writes by hand.
2. **Failure replay** — any failing example is persisted in the
   ``.hypothesis/`` example database and replayed FIRST on the next run,
   so a regression is caught in milliseconds instead of rediscovered by
   chance. Shrinking reduces the failure to its minimal form before it is
   ever shown to a human.

The machines below target the two components with the sharpest invariants:
``ApprovalCache`` (monotonic approval — never regresses) and
``MemoryStore`` lifecycle (tombstone/pin/invalidate coherence).
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import hypothesis.strategies as st
from hypothesis import HealthCheck, settings
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule

from runtime.approval_cache import ApprovalCache, ApprovalScope

# ---------------------------------------------------------------------------
# ApprovalCache monotonicity machine
# ---------------------------------------------------------------------------

_SERVERS = ["alpha", "beta"]
_TOOLS = ["read_file", "write_file", "exec"]
_PATHS = ["/a", "/b"]


def _action(server: str, tool: str, path: str) -> dict:
    return {"type": "mcp", "server": server, "tool": tool, "args": {"path": path}}


class ApprovalCacheMachine(RuleBasedStateMachine):
    """Shadow-model the cache: every action the model covers must be approved.

    The monotonic invariant is the whole point of the adoption — the model
    only ever ADDS coverage, so if the cache ever answers False for a
    covered action, approval state regressed mid-session.
    """

    def __init__(self) -> None:
        super().__init__()
        self.cache = ApprovalCache()
        self.model_exact: set[tuple] = set()
        self.model_tool: set[tuple[str, str]] = set()
        self.model_server: set[str] = set()

    def _covered(self, server: str, tool: str, path: str) -> bool:
        key = (server, tool, path)
        return (
            key in self.model_exact
            or (server, tool) in self.model_tool
            or server in self.model_server
        )

    @rule(
        server=st.sampled_from(_SERVERS),
        tool=st.sampled_from(_TOOLS),
        path=st.sampled_from(_PATHS),
    )
    def approve_exact(self, server: str, tool: str, path: str) -> None:
        self.cache.approve(_action(server, tool, path), scope=ApprovalScope.EXACT)
        self.model_exact.add((server, tool, path))

    @rule(
        server=st.sampled_from(_SERVERS),
        tool=st.sampled_from(_TOOLS),
        path=st.sampled_from(_PATHS),
    )
    def approve_tool_scope(self, server: str, tool: str, path: str) -> None:
        self.cache.approve(_action(server, tool, path), scope=ApprovalScope.TOOL)
        self.model_tool.add((server, tool))

    @rule(
        server=st.sampled_from(_SERVERS),
        tool=st.sampled_from(_TOOLS),
        path=st.sampled_from(_PATHS),
    )
    def approve_server_scope(self, server: str, tool: str, path: str) -> None:
        self.cache.approve(_action(server, tool, path), scope=ApprovalScope.SERVER)
        self.model_server.add(server)

    @invariant()
    def coverage_is_monotonic_and_sound(self) -> None:
        for server in _SERVERS:
            for tool in _TOOLS:
                for path in _PATHS:
                    covered = self._covered(server, tool, path)
                    actual = self.cache.is_approved(_action(server, tool, path))
                    if covered:
                        # Monotonicity: once covered, never revoked.
                        assert actual, (
                            f"REGRESSION: {server}/{tool}/{path} lost approval mid-session"
                        )
                    else:
                        # Soundness: no phantom approvals.
                        assert not actual, (
                            f"PHANTOM: {server}/{tool}/{path} approved without any grant"
                        )


ApprovalCacheCase = ApprovalCacheMachine.TestCase
ApprovalCacheCase.settings = settings(
    max_examples=15,
    stateful_step_count=25,
    suppress_health_check=list(HealthCheck),
    deadline=None,
)

# ---------------------------------------------------------------------------
# MemoryStore lifecycle machine
# ---------------------------------------------------------------------------

_CONTENTS = [f"fact-{i}" for i in range(6)]  # small pool -> dedup collisions exercised


class MemoryStoreMachine(RuleBasedStateMachine):
    """Lifecycle invariants over add/invalidate/soft-delete/restore/pin.

    Shadow model tracks per-content state; the store must agree after every
    step. The small content pool forces deterministic-ID collisions,
    exercising the dedup/resurrect path sequential tests rarely hit. Lookup
    uses the id captured at insertion — never a re-``add`` — because a
    mutating lookup would corrupt the very state being verified.
    """

    def __init__(self) -> None:
        super().__init__()
        self._tmpdir = Path(tempfile.mkdtemp(prefix="memsm-"))
        from memory.store import MemoryStore

        self.store = MemoryStore(
            self._tmpdir, db_path=self._tmpdir / "brain" / "memory.db", enable_vector=False
        )
        # content -> tracked state
        self.model: dict[str, dict] = {}

    def teardown(self) -> None:
        try:
            self.store.close()
        finally:
            shutil.rmtree(self._tmpdir, ignore_errors=True)

    @rule(content=st.sampled_from(_CONTENTS))
    def add_memory(self, content: str) -> None:
        mem = self.store.add("semantic", content)
        assert mem is not None
        state = self.model.setdefault(
            content, {"deleted": False, "pinned": False, "id": mem.id}
        )
        if state["deleted"]:
            # Re-adding a tombstoned memory resurrects it (documented dedup semantics).
            state["deleted"] = False

    @rule(content=st.sampled_from(_CONTENTS))
    def maybe_invalidate(self, content: str) -> None:
        if content not in self.model:
            return
        # Invalidate never errors regardless of lifecycle state — that IS
        # the property; the visibility invariant does not depend on it.
        self.store.invalidate(self.model[content]["id"])

    @rule(content=st.sampled_from(_CONTENTS))
    def maybe_soft_delete(self, content: str) -> None:
        if content not in self.model:
            return
        state = self.model[content]
        deleted = self.store.soft_delete(state["id"])
        if state["pinned"]:
            # Pinned memories REFUSE soft-delete — the invariant under test.
            assert not deleted, "pinned memory accepted soft-delete"
        elif not state["deleted"]:
            assert deleted, "unpinned live memory refused soft-delete"
            state["deleted"] = True

    @rule(content=st.sampled_from(_CONTENTS))
    def maybe_pin(self, content: str) -> None:
        if content not in self.model or self.model[content]["deleted"]:
            return
        state = self.model[content]
        if self.store.pin(state["id"], True):
            state["pinned"] = True

    @invariant()
    def visibility_coherent(self) -> None:
        visible_contents = {m.content for m in self.store.list_all(limit=500)}
        for content, state in self.model.items():
            if state["deleted"]:
                assert content not in visible_contents, f"tombstoned {content!r} still visible"
            else:
                assert content in visible_contents, f"live {content!r} missing from listing"

    @invariant()
    def history_never_loses_birth(self) -> None:
        # Every content the model knows has a CREATED event — birth records
        # are written in the insert transaction and can never be orphaned.
        from memory.provenance import EVENT_CREATED

        for content, state in self.model.items():
            events = [h["event"] for h in self.store.memory_history(state["id"])]
            assert EVENT_CREATED in events, f"{content!r} exists without a creation record"


MemoryStoreCase = MemoryStoreMachine.TestCase
MemoryStoreCase.settings = settings(
    max_examples=8,
    stateful_step_count=15,
    suppress_health_check=list(HealthCheck),
    deadline=None,
)
