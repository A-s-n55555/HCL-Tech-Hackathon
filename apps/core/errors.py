"""core.errors. STAND-IN written by M2 against section 5.5 of the Team guide; owner M1."""


class DomainError(Exception):
    def __init__(self, code, message, fields=None, status=422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.fields = fields or {}
        self.status = status
