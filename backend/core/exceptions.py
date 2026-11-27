"""API exception handling that never echoes data back in server errors."""

from __future__ import annotations

import logging
from typing import Any

from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger("mindcare.errors")


def safe_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    response = exception_handler(exc, context)
    if response is not None:
        return response
    view = context.get("view")
    # Log the exception type and view only. The message may contain data.
    logger.error("Unhandled %s in %s", type(exc).__name__, type(view).__name__ if view else "?")
    return Response({"detail": "Something went wrong. Please try again."}, status=500)
