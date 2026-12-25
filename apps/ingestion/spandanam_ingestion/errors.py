"""Errors with messages that are safe to store and show to an administrator."""
import uuid


class SourceError(Exception):
    """One publisher's feed could not be used. Never aborts the whole run."""


class FetchError(SourceError):
    pass


class ParseError(SourceError):
    pass


class SourceConfigError(RuntimeError):
    """sources.yaml is missing or invalid."""


class RunAlreadyActive(RuntimeError):
    """Another ingestion run holds the run lock."""

    def __init__(self, run_id: uuid.UUID | None):
        super().__init__("An ingestion run is already active.")
        self.run_id = run_id
