"""Application logging.

uvicorn configures only its own loggers; without this, INFO messages of the `app` package
(e.g. "Scheduler started with 2 job(s)") were dropped and only warnings/errors reached the
console. Records still propagate, so pytest's `caplog` sees them.

Never log passwords, password hashes, tokens or cookies (NFR-04).
"""

import logging

APP_LOGGER = "app"
LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"
_HANDLER_NAME = "stets-console"


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Send `app.*` records at `level` and above to stderr. Safe to call more than once."""
    logger = logging.getLogger(APP_LOGGER)
    logger.setLevel(level)
    if not any(handler.get_name() == _HANDLER_NAME for handler in logger.handlers):
        handler = logging.StreamHandler()
        handler.set_name(_HANDLER_NAME)
        handler.setFormatter(logging.Formatter(LOG_FORMAT))
        logger.addHandler(handler)
    return logger
