import json
import logging
import sys
import threading
from datetime import timedelta

from spandanam_ingestion import scheduler
from spandanam_ingestion.errors import RunAlreadyActive
from spandanam_ingestion.logs import JsonFormatter


def test_polls_every_15_minutes_without_overlap():
    built = scheduler.build_scheduler(lambda: None)
    [job] = built.get_jobs()
    assert job.trigger.interval == timedelta(minutes=15)
    assert job.max_instances == 1 and job.coalesce is True


def test_first_poll_happens_at_startup():
    polled = threading.Event()
    built = scheduler.build_scheduler(polled.set)
    built.start()
    try:
        assert polled.wait(5)
    finally:
        built.shutdown()


def test_a_failed_or_blocked_poll_does_not_kill_the_scheduler(monkeypatch):
    for error in (RunAlreadyActive(None), RuntimeError("database down")):
        def fail(*_, error=error, **__):
            raise error
        monkeypatch.setattr(scheduler, "run_ingestion", fail)
        scheduler.poll([], threading.Event())


def test_logs_are_json_with_run_and_source():
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.LogRecord("spandanam.ingestion", logging.ERROR, "", 0, "failed %s", ("x",), sys.exc_info())
    record.run_id, record.source_id = "r1", "one"
    line = json.loads(JsonFormatter().format(record))
    assert (line["severity"], line["message"], line["run_id"], line["source_id"]) == ("ERROR", "failed x", "r1", "one")
    assert "boom" in line["exception"] and line["timestamp"].endswith("+00:00")
