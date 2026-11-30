class AppError(Exception):
    """An expected, actionable operational error (CLI exit code 1)."""


class RepositoryBusy(AppError):
    """A backup or baseline writer holds the repository lock (CLI exit code 3)."""
