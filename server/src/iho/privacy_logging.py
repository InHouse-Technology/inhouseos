"""Sanitize records before any handler can emit them, including SDK exceptions."""
from __future__ import annotations

import logging
import traceback

from iho.sanitizer import sanitize


def install_privacy_logging() -> None:
    previous = logging.getLogRecordFactory()
    if getattr(previous, "_iho_privacy", False):
        return

    def factory(*args, **kwargs):
        record = previous(*args, **kwargs)
        # The SDK's DEBUG messages include whole requests (even base64 uploads) and
        # search queries. Keep payloads out of logs altogether, regardless of policy.
        if record.name.startswith("mcp.") and record.levelno < logging.INFO:
            record.msg = "MCP debug payload omitted"
        else:
            record.msg = sanitize(record.getMessage()).text
        record.args = ()
        if record.exc_info:
            record.exc_text = sanitize("".join(traceback.format_exception(*record.exc_info))).text
            record.exc_info = None
        if record.stack_info:
            record.stack_info = sanitize(record.stack_info).text
        return record

    factory._iho_privacy = True
    logging.setLogRecordFactory(factory)
