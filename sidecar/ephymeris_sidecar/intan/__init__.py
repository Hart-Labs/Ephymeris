"""Intan RHX integration, over its TCP command socket and two data sockets. Stdlib only.

**RHX may be slow, absent or dead and none of that may stall or fail a behavior session.** The one
exception is *starting* a recording, which refuses before any box is started.
"""
