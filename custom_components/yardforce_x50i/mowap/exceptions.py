"""Errors raised by the MOWAP library."""


class MowerError(Exception):
    """Base class for all errors of this library."""


class MowerConnectionError(MowerError):
    """The mower cannot be reached or the connection was lost."""


class MowerTimeoutError(MowerError):
    """The mower did not reply in time.

    After a command that changes something, the outcome is unknown: the mower may
    have carried it out.
    """


class ForbiddenCommandError(MowerError):
    """The frame would reset the mower or start a firmware update."""
