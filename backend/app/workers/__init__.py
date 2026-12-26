"""Background job execution.

Phase 0 uses an in-process foundation only. Background run workers arrive with
the run pipeline. See ``docs/architecture.md`` for the documented limitations of
in-process jobs and the upgrade path to a dedicated worker queue.
"""
