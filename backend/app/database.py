"""Backward-compatible database imports.

New code should import from ``app.db.mongo`` or ``app.db.indexes``.
"""

from app.db.mongo import (
    appointments,
    benchmark_runs,
    call_turns,
    calls,
    client,
    clinic,
    clinic_knowledge,
    close_database,
    doctors,
    initialize_database,
    slots,
    users,
)

__all__ = [
    "appointments",
    "benchmark_runs",
    "call_turns",
    "calls",
    "client",
    "clinic",
    "clinic_knowledge",
    "close_database",
    "doctors",
    "initialize_database",
    "slots",
    "users",
]
