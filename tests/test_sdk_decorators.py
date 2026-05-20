"""Tests for SDK decorators — issue #308: Validate task decorator timeout values."""
import pytest
from src.sdk.decorators import task


class TestTaskDecoratorValidation:
    """Tests for timeout and retries validation in @task decorator."""

    def test_negative_timeout_raises(self):
        with pytest.raises(ValueError, match="timeout must be a positive number"):
            @task(timeout=-1)
            async def my_task():
                pass

    def test_zero_timeout_raises(self):
        with pytest.raises(ValueError, match="timeout must be a positive number"):
            @task(timeout=0)
            async def my_task():
                pass

    def test_string_timeout_raises(self):
        with pytest.raises(ValueError, match="timeout must be a positive number"):
            @task(timeout="fast")
            async def my_task():
                pass

    def test_none_timeout_raises(self):
        with pytest.raises(ValueError, match="timeout must be a positive number"):
            @task(timeout=None)
            async def my_task():
                pass

    def test_valid_timeout_works(self):
        @task(timeout=30)
        async def my_task():
            return "ok"
        assert my_task.__task_config__["timeout"] == 30

    def test_valid_float_timeout_works(self):
        @task(timeout=0.5)
        async def my_task():
            return "ok"
        assert my_task.__task_config__["timeout"] == 0.5

    def test_default_timeout_is_300(self):
        @task()
        async def my_task():
            return "ok"
        assert my_task.__task_config__["timeout"] == 300

    def test_negative_retries_raises(self):
        with pytest.raises(ValueError, match="retries must be non-negative"):
            @task(retries=-1)
            async def my_task():
                pass

    def test_valid_retries_works(self):
        @task(retries=3)
        async def my_task():
            return "ok"
        assert my_task.__task_config__["retries"] == 3
