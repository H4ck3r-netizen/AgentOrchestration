"""Tests for reducer error persistence (Issue #4758)."""

import pytest
from src.orchestrator.engine import ReducerError, ReducerErrorLog, OrchestrationEngine


class TestReducerError:
    def test_create_reducer_error(self):
        error = ReducerError(
            reducer_id="r1",
            error=ValueError("test error"),
            event={"type": "test"},
        )
        assert error.reducer_id == "r1"
        assert error.error_type == "ValueError"
        assert error.error_message == "test error"
        assert error.event == {"type": "test"}
        assert error.id is not None

    def test_to_dict(self):
        error = ReducerError(
            reducer_id="r1",
            error=RuntimeError("fail"),
            event={"key": "val"},
            timestamp=1234567890.0,
        )
        d = error.to_dict()
        assert d["reducer_id"] == "r1"
        assert d["error_type"] == "RuntimeError"
        assert d["error_message"] == "fail"
        assert d["event"] == {"key": "val"}
        assert d["timestamp"] == 1234567890.0


class TestReducerErrorLog:
    def setup_method(self):
        self.log = ReducerErrorLog()

    def test_record_error(self):
        error = ReducerError("r1", ValueError("test"), {"type": "test"})
        self.log.record(error)
        assert self.log.get_error_count() == 1

    def test_record_multiple_errors(self):
        for i in range(5):
            self.log.record(ReducerError(f"r{i}", ValueError(f"err {i}"), {}))
        assert self.log.get_error_count() == 5

    def test_get_errors_all(self):
        self.log.record(ReducerError("r1", ValueError("e1"), {}))
        self.log.record(ReducerError("r2", RuntimeError("e2"), {}))
        errors = self.log.get_errors()
        assert len(errors) == 2

    def test_get_errors_filtered_by_reducer(self):
        self.log.record(ReducerError("r1", ValueError("e1"), {}))
        self.log.record(ReducerError("r2", RuntimeError("e2"), {}))
        self.log.record(ReducerError("r1", TypeError("e3"), {}))
        errors = self.log.get_errors(reducer_id="r1")
        assert len(errors) == 2
        assert all(e["reducer_id"] == "r1" for e in errors)

    def test_get_errors_filtered_by_type(self):
        self.log.record(ReducerError("r1", ValueError("e1"), {}))
        self.log.record(ReducerError("r2", ValueError("e2"), {}))
        self.log.record(ReducerError("r3", RuntimeError("e3"), {}))
        errors = self.log.get_errors(error_type="ValueError")
        assert len(errors) == 2
        assert all(e["error_type"] == "ValueError" for e in errors)

    def test_get_errors_most_recent_first(self):
        self.log.record(ReducerError("r1", ValueError("old"), {}))
        self.log.record(ReducerError("r1", ValueError("new"), {}))
        errors = self.log.get_errors()
        assert errors[0]["error_message"] == "new"
        assert errors[1]["error_message"] == "old"

    def test_get_errors_limit(self):
        for i in range(20):
            self.log.record(ReducerError("r1", ValueError(f"e{i}"), {}))
        errors = self.log.get_errors(limit=5)
        assert len(errors) == 5

    def test_get_error_count_by_reducer(self):
        self.log.record(ReducerError("r1", ValueError("e1"), {}))
        self.log.record(ReducerError("r1", ValueError("e2"), {}))
        self.log.record(ReducerError("r2", ValueError("e3"), {}))
        assert self.log.get_error_count("r1") == 2
        assert self.log.get_error_count("r2") == 1

    def test_eviction_when_over_max(self):
        log = ReducerErrorLog(max_errors=5)
        for i in range(10):
            log.record(ReducerError("r1", ValueError(f"e{i}"), {}))
        assert log.get_error_count() == 5
        # Oldest should be evicted
        errors = log.get_errors()
        assert errors[0]["error_message"] == "e9"
        assert errors[-1]["error_message"] == "e5"

    def test_clear_all(self):
        self.log.record(ReducerError("r1", ValueError("e1"), {}))
        self.log.record(ReducerError("r2", ValueError("e2"), {}))
        cleared = self.log.clear()
        assert cleared == 2
        assert self.log.get_error_count() == 0

    def test_clear_by_reducer(self):
        self.log.record(ReducerError("r1", ValueError("e1"), {}))
        self.log.record(ReducerError("r2", ValueError("e2"), {}))
        self.log.record(ReducerError("r1", ValueError("e3"), {}))
        cleared = self.log.clear(reducer_id="r1")
        assert cleared == 2
        assert self.log.get_error_count() == 1
        remaining = self.log.get_errors()
        assert remaining[0]["reducer_id"] == "r2"


class TestOrchestrationEngineReducerErrors:
    def setup_method(self):
        self.engine = OrchestrationEngine()

    def test_engine_has_reducer_error_log(self):
        assert hasattr(self.engine, 'reducer_errors')
        assert isinstance(self.engine.reducer_errors, ReducerErrorLog)

    def test_process_reducer_event_success(self):
        result = self.engine.process_reducer_event("r1", {"type": "test"})
        assert result is True

    def test_process_reducer_event_persists_error(self):
        result = self.engine.process_reducer_event(
            "r1", {"_simulate_error": True}
        )
        assert result is False
        assert self.engine.reducer_errors.get_error_count() == 1

    def test_process_reducer_event_error_details(self):
        self.engine.process_reducer_event(
            "my-reducer", {"_simulate_error": True, "data": "test"}
        )
        errors = self.engine.reducer_errors.get_errors(reducer_id="my-reducer")
        assert len(errors) == 1
        assert errors[0]["reducer_id"] == "my-reducer"
        assert errors[0]["error_type"] == "RuntimeError"
        assert "Simulated reducer error" in errors[0]["error_message"]
        assert errors[0]["event"]["data"] == "test"

    def test_process_reducer_event_empty_id_raises(self):
        result = self.engine.process_reducer_event("", {"type": "test"})
        assert result is False
        errors = self.engine.reducer_errors.get_errors()
        assert len(errors) == 1
        assert errors[0]["error_type"] == "ValueError"

    def test_process_reducer_event_non_dict_raises(self):
        result = self.engine.process_reducer_event("r1", "not-a-dict")
        assert result is False
        errors = self.engine.reducer_errors.get_errors()
        assert len(errors) == 1
        assert errors[0]["error_type"] == "TypeError"

    def test_multiple_reducer_errors_tracked_separately(self):
        self.engine.process_reducer_event("r1", {"_simulate_error": True})
        self.engine.process_reducer_event("r2", {"_simulate_error": True})
        self.engine.process_reducer_event("r1", {"_simulate_error": True})
        assert self.engine.reducer_errors.get_error_count("r1") == 2
        assert self.engine.reducer_errors.get_error_count("r2") == 1
