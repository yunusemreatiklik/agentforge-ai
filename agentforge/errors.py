"""Explicit upstream failure for recoverable dependency outages."""
class DependencyError(RuntimeError):
    pass
