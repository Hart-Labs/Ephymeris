"""The per-run trial seed. A repeated trial order is a confound that looks like data: the sequence
becomes a cue the animal can learn.

**The board can't draw it.** Opening the serial port also resets the Mega, so ``micros()`` at
``START`` measures the fixed reset-to-START interval: a few hundred reachable seeds. An AVR has no
entropy source either. So the host draws it from a CSPRNG at the operator's click.

The range is `[1, 2**31 - 2]`: ``randomSeed(0)`` is a **no-op**, and avr-libc's ``random()`` folds
anything above its state space, which would make the value logged differ from the state in use.
"""

from __future__ import annotations

import hashlib
import secrets
import time

#: Inclusive bounds of a usable seed — see the module docstring.
SEED_MIN = 1
SEED_MAX = 2**31 - 2


def new_trial_seed() -> int:
    """A fresh, unpredictable seed for one box's run.

    ``secrets`` is the load-bearing entropy: it is OS-backed and is on its own
    sufficient for the guarantee this function exists to make. The two clocks
    are mixed in rather than relied upon — the operator's start click is the
    entropy the experiment *conceptually* wants, and folding it in through a
    hash can only ever add to the CSPRNG draw, never dilute it. Reading it here
    (rather than on the board) is what makes it the click at all.

    The digest is far wider than the output range, so reducing it to the
    Park–Miller state space leaves a modulo bias below any scale that could
    matter.
    """
    material = b"".join(
        (
            secrets.token_bytes(32),
            # Wall clock: when the operator clicked, to the nanosecond.
            time.time_ns().to_bytes(8, "big"),
            # Monotonic clock: unaffected by an NTP step or a manual clock
            # change, so two runs across one of those still differ here.
            time.perf_counter_ns().to_bytes(8, "big"),
        )
    )
    digest = hashlib.blake2b(material, digest_size=16).digest()
    return int.from_bytes(digest, "big") % (SEED_MAX - SEED_MIN + 1) + SEED_MIN
