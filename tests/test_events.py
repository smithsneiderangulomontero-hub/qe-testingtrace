import json

from qe_testingtrace.storage.events import EventLog, summarize


def test_emit_writes_one_json_line_per_event(tmp_path):
    log = EventLog(tmp_path / "a" / "events.jsonl", "r1")
    log.emit("run.start", target="https://x", skip=None)
    log.emit("case.end", "error", case_key="A", ms=12)
    lines = (tmp_path / "a" / "events.jsonl").read_text().splitlines()
    first, second = (json.loads(x) for x in lines)
    assert first["event"] == "run.start" and first["level"] == "info" and "skip" not in first
    assert second["case_key"] == "A" and second["ms"] == 12 and second["level"] == "error"
    assert first["ts"].endswith(("+00:00",)) or "T" in first["ts"]


def test_long_text_is_clipped_and_newlines_stay_escaped(tmp_path):
    log = EventLog(tmp_path / "e.jsonl", "r1")
    log.emit("x", detail="a\nb" + "z" * 2000)
    raw = (tmp_path / "e.jsonl").read_text()
    assert raw.count("\n") == 1  # el salto del texto queda escapado dentro del JSON
    assert len(json.loads(raw)["detail"]) == 500


def test_rotation_by_size_keeps_one_previous_file(tmp_path):
    log = EventLog(tmp_path / "e.jsonl", "r1", max_bytes=300)
    for i in range(30):
        log.emit("tick", n=i)
    assert (tmp_path / "e.jsonl.1").exists()
    assert (tmp_path / "e.jsonl").stat().st_size < 600
    events = log.read(limit=0)
    assert events[-1]["n"] == 29 and len(events) < 30  # lo más antiguo se descartó


def test_read_filters_by_run_skips_corrupt_lines_and_limits(tmp_path):
    path = tmp_path / "e.jsonl"
    EventLog(path, "r1").emit("a")
    path.write_text(path.read_text() + "{corrupto\n[1,2]\n")
    EventLog(path, "r2").emit("b")
    EventLog(path, "r2").emit("c")
    reader = EventLog(path)
    assert [e["event"] for e in reader.read("r2")] == ["b", "c"]
    assert [e["event"] for e in reader.read()] == ["a", "b", "c"]
    assert [e["event"] for e in reader.read(limit=1)] == ["c"]
    assert reader.latest_run_id() == "r2"


def test_io_failure_never_raises(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    log = EventLog(blocker / "sub" / "e.jsonl", "r1")  # el padre es un archivo
    log.emit("a")
    log.emit("b")  # no lanza; solo avisa una vez


def test_summarize_hides_base_fields():
    text = summarize(
        {"ts": "t", "run_id": "r", "event": "e", "level": "info", "case_key": "A", "ms": 3}
    )
    assert text == "ms=3"
