import json

from qe_testingtrace.domain.models import Status
from qe_testingtrace.storage.knowledge import KnowledgeBase
from qe_testingtrace.storage.runs import RunStore

from .conftest import make_result


def test_run_store_roundtrip_and_retention(tmp_path):
    store = RunStore(tmp_path / "a" / "runs.json", max_runs=2)
    for i in range(4):
        store.append({"run_id": str(i)})
    assert [r["run_id"] for r in store.load()] == ["2", "3"]
    assert store.latest() == {"run_id": "3"}
    assert not list(tmp_path.rglob("*.tmp"))


def test_run_store_quarantines_corrupt_file(tmp_path):
    path = tmp_path / "runs.json"
    path.write_text("{not json")
    store = RunStore(path)
    assert store.load() == []
    assert list(tmp_path.glob("runs.json.corrupt-*"))
    store.append({"run_id": "x"})
    assert json.loads(path.read_text()) == [{"run_id": "x"}]


def test_knowledge_creates_base_rules_and_skips_repeated_passes(tmp_path):
    kb = KnowledgeBase(tmp_path / "docs" / "rules.md")
    assert kb.record("r1", "https://x", [make_result()]) == 1
    assert kb.record("r2", "https://x", [make_result()]) == 0
    assert "BR-01" in kb.path.read_text()


def test_knowledge_failure_streak_resets_after_pass(tmp_path):
    kb = KnowledgeBase(tmp_path / "rules.md")
    fail = make_result(status=Status.FAILED, detail="boom\n- injected")
    kb.record("r1", "https://x", [fail])
    kb.record("r2", "https://x", [fail])
    _, streaks = kb.load()
    assert streaks == {"sd-pos-01": 2}
    assert "\n- injected" not in kb.path.read_text()

    assert kb.record("r3", "https://x", [make_result()]) == 1
    assert kb.load()[1] == {}
