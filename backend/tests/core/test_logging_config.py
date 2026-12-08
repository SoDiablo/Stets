"""Application logging: INFO messages of the `app` package are no longer dropped (M1-KUS-04)."""

import logging

import pytest

from app.core import scheduler
from app.core.logging_config import APP_LOGGER, configure_logging


def test_configure_logging_is_idempotent():
    configure_logging()
    configure_logging()

    logger = logging.getLogger(APP_LOGGER)
    assert logger.level == logging.INFO
    assert [h.get_name() for h in logger.handlers].count("stets-console") == 1
    assert logger.propagate  # pytest's caplog and any root handler still receive the records


def test_app_info_messages_are_emitted(caplog: pytest.LogCaptureFixture):
    # No caplog.set_level here: the record must pass the `app` logger's own level (INFO).
    # Before configure_logging the effective level was WARNING and this message was lost.
    configure_logging()
    scheduler.clear_registrations()
    running = scheduler.start_scheduler()
    running.shutdown(wait=False)

    assert "Scheduler started" in caplog.text


def test_debug_messages_stay_hidden(caplog: pytest.LogCaptureFixture):
    configure_logging()

    logging.getLogger("app.test").debug("ayrıntı")

    assert "ayrıntı" not in caplog.text
