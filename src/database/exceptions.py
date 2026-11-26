from __future__ import annotations


class DatabaseError(Exception):
    pass


class ConnectionLostError(DatabaseError):
    pass


class NotFoundError(DatabaseError):
    pass


class DuplicateError(DatabaseError):
    pass


class ValidationError(DatabaseError):
    pass
