"""Domain errors raised by services. Owner: M1.

Services raise DomainError(code, message, fields=None, status=422). HTML views turn it into a
form error or messages.error; JSON views return core.permissions.api_error(**err.as_kwargs()).
"""


class DomainError(Exception):
    def __init__(self, code, message, fields=None, status=422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.fields = fields or {}
        self.status = status

    def as_kwargs(self):
        return {"code": self.code, "message": self.message, "status": self.status, "fields": self.fields}

    def __str__(self):
        return f"{self.code}: {self.message}"
