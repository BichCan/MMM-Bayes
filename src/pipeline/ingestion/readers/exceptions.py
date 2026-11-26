"""Exception hierarchy for ingestion readers."""

from __future__ import annotations


class ReaderError(Exception):
    """Base exception for all reader errors."""

    pass


class FileNotFoundReaderError(ReaderError):
    """Raised when file does not exist."""

    pass


class InvalidFileError(ReaderError):
    """Raised when file is not a valid file (e.g., is a directory)."""

    pass


class EmptyFileError(ReaderError):
    """Raised when file is empty or has no data rows/columns."""

    pass


class UnsupportedFormatError(ReaderError):
    """Raised when file extension is not supported."""

    def __init__(self, extension: str, supported: list[str], message: str | None = None):
        self.extension = extension
        self.supported = supported
        if message:
            super().__init__(message)
        else:
            super().__init__(
                f"Unsupported file format: '{extension}'. "
                f"Supported formats: {supported}"
            )


class ParseError(ReaderError):
    """Raised when file content cannot be parsed."""

    pass


class EncodingError(ReaderError):
    """Raised when file encoding cannot be detected or decoded."""

    pass
