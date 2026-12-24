"""Session prefixes, session records, and the live session runner.

Prefix/Session/SessionAnimalRun records live
in the same SQLite database as cohorts; the actual per-strobe
file writing is handled by `writer.py`, not the database.
"""
