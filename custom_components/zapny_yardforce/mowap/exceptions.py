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


class MowerOfflineError(MowerError):
    """The cloud reports that the mower is not connected to it. Nothing was sent."""


class MowerAuthError(MowerError):
    """The cloud refused the account."""


class AccountLockedError(MowerAuthError):
    """The cloud locked the account after too many wrong passwords."""


class ForbiddenCommandError(MowerError):
    """The frame would reset the mower or start a firmware update."""
