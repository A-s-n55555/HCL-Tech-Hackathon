"""Gateway exceptions (owner M2). Callers catch these and fall back; they never reach a view."""


class LLMError(Exception):
    reason = "LLM_ERROR"


class LLMUnavailable(LLMError):
    """Timeout, connection refused or an HTTP error from the model server."""

    def __init__(self, reason="LLM_DOWN", detail=""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


class LLMInvalidOutput(LLMError):
    """The model's output failed JSON parsing or schema validation twice."""

    reason = "LLM_INVALID_OUTPUT"
