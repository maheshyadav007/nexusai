"""One family of errors. A harness that catches `EngineError` catches every refusal."""


class EngineError(Exception):
    """The caller did something the engine can't do (no such task, no open run, ...)."""


class LedgerError(EngineError, ValueError):
    """An entry breaks a rule of the book. The message says which rule and why."""


class LedgerConflict(EngineError):
    """Another writer already wrote this `seq`. Re-read the book and try again."""
