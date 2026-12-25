"""A scoring profile inferred from the stream itself, the fallback when no profile resolves. It
works because strobe codes are never renumbered: a code means the same in every file.

- **the conditions**: the onset codes (`ODOR_n_ON`) that appear.
- **the correct answer**: from what the firmware judged. `FLUID_x` and `WATER_UNPOKE_EARLY_x` come
  only from the correct well, `WATER_POKE_ERROR_x` only from the wrong one. Majority over the
  trials.
- **the outcome names**: the registry, retired names included.

It cannot know a condition the session never presented, the operator's labels or the authored
window.

ONE HONEST LIMIT: a condition never answered all session has no side. It still becomes a metric,
because its onset must stay a trial boundary, and takes the higher-numbered slot. With no answers it
counts nothing, except at most one trial in a stream cut mid-poke.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from ....rig import registry
from ....rig.registry import Vocabulary
from ....tasks.profile import LiveMetric, TaskProfile

#: The shape of a stimulus onset — `ODOR_3_ON`, a hypothetical `TONE_2_ON`.
#: The same rule the task editor's picker applies, and for the same reason:
#: a bare `_ON$` would match `LIGHTS_ON`, the per-trial availability cue, and
#: every trial would look like its own condition.
_ONSET = re.compile(r"_\d+_ON$")

#: What the generator writes for every declared metric (`taskdef/generate.py`),
#: so an inferred run charts at the same resolution as a declared one.
INFERRED_WINDOW = 20

#: `task_name` when the document names no sketch — shown on profile groups.
FALLBACK_NAME = "Inferred from strobes"


@dataclass(frozen=True)
class _Slot:
    """One response port's codes, resolved to numbers."""

    number: int
    enter: int
    error: int
    early: int
    reward: int
    label: str


def infer_profile(
    codes: list[int],
    *,
    sketch_name: str | None = None,
    vocabulary: Vocabulary | None = None,
) -> TaskProfile | None:
    """Build a scoring profile from a recorded stream, or `None` if the stream
    presents no recognisable condition at all.

    Pure given its inputs; the default vocabulary is the shipped registry,
    which is package data behind a cache. `sketch_name` is only a label — it
    names the profile group in Analytics and decides nothing about scoring.
    """
    vocab = vocabulary if vocabulary is not None else registry.vocabulary()

    onsets = {e.code: e.name for e in vocab if _ONSET.search(e.name)}
    seen = set(codes)
    present = sorted(code for code in onsets if code in seen)
    if not present:
        return None

    slots = _slots(vocab)
    withhold = _code_of(vocab, "WATER_POKE_NONE")
    sides = _infer_sides(codes, frozenset(present), slots, withhold)

    metrics: list[LiveMetric] = []
    for code in present:
        stimulus = onsets[code].removesuffix("_ON").replace("_", " ").lower()
        chosen = sides.get(code)
        if chosen == "withhold" and withhold is not None and slots:
            # The wrongness of an answered no-go doesn't depend on which port
            # answered it, so EVERY enter code closes the trial as a miss — the
            # same arrangement the generator writes for a declared no-go type.
            metrics.append(LiveMetric(
                id=f"inferred_{code}",
                label=f"P(withhold | {stimulus})",
                trigger_code=code,
                success_code=withhold,
                alternate_codes=no_go_alternates(vocab),
                window_size=INFERRED_WINDOW,
            ))
            continue
        correct = chosen if isinstance(chosen, _Slot) else _fallback_slot(slots)
        if correct is None:
            return None  # a registry with no port slots cannot score anything
        other = next((s for s in slots if s.number != correct.number), correct)
        metrics.append(LiveMetric(
            id=f"inferred_{code}",
            label=f"P({correct.label} | {stimulus})",
            trigger_code=code,
            success_code=correct.enter,
            alternate_codes=(other.enter,),
            window_size=INFERRED_WINDOW,
        ))

    # The whole registry, retired names included: a legacy stream really does
    # carry grammar 1's terminators, and a name — even "END_INCORRECT_ITI" —
    # reads better in a raw log than a bare number. Retired names match none
    # of the outcome patterns, so they label without scoring.
    strobes = {entry.code: entry.name for entry in vocab}
    strobes.update({code: name for code, name in vocab.retired.items()})

    return TaskProfile(
        task_name=sketch_name or FALLBACK_NAME,
        kind="behavior",
        strobes=strobes,
        live_metrics=metrics,
    )


def _infer_sides(
    codes: list[int],
    boundaries: frozenset[int],
    slots: list[_Slot],
    withhold: int | None,
) -> dict[int, _Slot | str | None]:
    """The correct answer per condition, by majority of settled trials, each delimited as scoring
    delimits it.

    - `FLUID_x` / `WATER_UNPOKE_EARLY_x`: a vote **for** slot x.
    - `WATER_POKE_ERROR_x`: a vote for the *other* slot, only when exactly two exist.
    - `WATER_POKE_NONE`: a vote for a withhold condition, weighed against rewards and early releases
      only. A no-go false alarm emits the well's error code, so counting errors would read a mostly
      failed no-go as a go.

    A tie breaks toward the reward evidence, then the higher slot: the *same* way on every rescan,
    or a run would flip between profile groups.
    """
    for_slot: dict[int, dict[int, int]] = {}
    reward_votes: dict[int, dict[int, int]] = {}
    #: Votes from the go-only codes (a reward or an early release): what a
    #: withhold vote is weighed against.
    go_votes: dict[int, int] = {}
    withhold_votes: dict[int, int] = {}

    by_evidence: dict[int, tuple[_Slot, bool]] = {}
    for slot in slots:
        by_evidence[slot.reward] = (slot, True)
        by_evidence[slot.early] = (slot, False)
    error_to_other: dict[int, _Slot] = {}
    if len(slots) == 2:
        error_to_other[slots[0].error] = slots[1]
        error_to_other[slots[1].error] = slots[0]

    open_condition: int | None = None
    for code in codes:
        if code in boundaries:
            open_condition = code
            continue
        if open_condition is None:
            continue
        evidence = by_evidence.get(code)
        if evidence is not None:
            slot, is_reward = evidence
            votes = for_slot.setdefault(open_condition, {})
            votes[slot.number] = votes.get(slot.number, 0) + 1
            go_votes[open_condition] = go_votes.get(open_condition, 0) + 1
            if is_reward:
                rewards = reward_votes.setdefault(open_condition, {})
                rewards[slot.number] = rewards.get(slot.number, 0) + 1
            continue
        other = error_to_other.get(code)
        if other is not None:
            votes = for_slot.setdefault(open_condition, {})
            votes[other.number] = votes.get(other.number, 0) + 1
            continue
        if withhold is not None and code == withhold:
            withhold_votes[open_condition] = withhold_votes.get(open_condition, 0) + 1

    out: dict[int, _Slot | str | None] = {}
    for condition in boundaries:
        votes = for_slot.get(condition, {})
        held = withhold_votes.get(condition, 0)
        if held > go_votes.get(condition, 0):
            out[condition] = "withhold"
            continue
        if not votes:
            out[condition] = None
            continue
        rewards = reward_votes.get(condition, {})
        best = max(
            votes,
            key=lambda number: (votes[number], rewards.get(number, 0), number),
        )
        out[condition] = next(s for s in slots if s.number == best)
    return out


def no_go_alternates(vocab: Vocabulary) -> tuple[int, ...]:
    """Every response port's enter code, in port-slot order: the alternates of
    a no-go metric.

    Needs only what the generator needs (`taskdef/generate.py` `_enter_codes`):
    a slot's enter code, however its error, break or reward codes resolve. The
    generator writes the same list in the same order, so a declared and an
    inferred no-go profile are the same document.
    """
    out: list[int] = []
    for number in sorted(vocab.port_slots):
        entry = vocab.get(vocab.port_slots[number].get("enter_code", ""))
        if entry is not None:
            out.append(entry.code)
    return tuple(out)


def _withhold_code(vocab: Vocabulary) -> int | None:
    """`WATER_POKE_NONE`'s code, retired or not.

    A snapshot recorded under the code keeps naming it after the Strobes page
    retires the name, and retired codes are never reissued, so the number still
    means "withheld" in every recorded run.
    """
    entry = vocab.get("WATER_POKE_NONE")
    if entry is not None:
        return entry.code
    retired = vocab.retired_entry("WATER_POKE_NONE")
    return retired.code if retired is not None else None


def widen_no_go(profile: TaskProfile, vocabulary: Vocabulary) -> TaskProfile:
    """The profile as it is SCORED: a no-go metric (success code `WATER_POKE_NONE`) that lists one
    alternate misses at every response port. Without this a poke at another port drops out of
    P(withhold).

    Applied to the scored copy, live and offline, never to the stored profile: its bytes and
    `profile_hash` must not move.
    """
    withhold = _withhold_code(vocabulary)
    every = no_go_alternates(vocabulary)
    if withhold is None or not every:
        return profile
    widened = False
    metrics: list[LiveMetric] = []
    for metric in profile.live_metrics:
        if metric.success_code == withhold and len(metric.alternate_codes) == 1:
            codes = tuple(dict.fromkeys((*metric.alternate_codes, *every)))
            if codes != metric.alternate_codes:
                metric = replace(metric, alternate_codes=codes)
                widened = True
        metrics.append(metric)
    return replace(profile, live_metrics=metrics) if widened else profile


def _slots(vocab: Vocabulary) -> list[_Slot]:
    """Every port slot whose codes all resolve, in slot order."""
    out: list[_Slot] = []
    for number in sorted(vocab.port_slots):
        fields = vocab.port_slots[number]
        resolved = {
            key: _code_of(vocab, fields.get(key, ""))
            for key in ("enter_code", "error_code", "break_code", "reward_code")
        }
        if any(code is None for code in resolved.values()):
            continue
        out.append(_Slot(
            number=number,
            enter=resolved["enter_code"],  # type: ignore[arg-type]
            error=resolved["error_code"],  # type: ignore[arg-type]
            early=resolved["break_code"],  # type: ignore[arg-type]
            reward=resolved["reward_code"],  # type: ignore[arg-type]
            label=_side_label(fields.get("enter_code", ""), number),
        ))
    return out


def _fallback_slot(slots: list[_Slot]) -> _Slot | None:
    """The deterministic orientation for a condition with no evidence — see
    the module docstring for why this is safe. Highest slot, matching the
    tie-break in `_infer_sides` so the two cannot disagree."""
    return slots[-1] if slots else None


def _side_label(enter_name: str, number: int) -> str:
    """`WATER_POKE_L` → "left well" — the historical suffix, read rather than
    assumed: a slot whose codes carry no side keeps its number instead."""
    if enter_name.endswith("_L"):
        return "left well"
    if enter_name.endswith("_R"):
        return "right well"
    return f"port {number}"


def _code_of(vocab: Vocabulary, name: str) -> int | None:
    entry = vocab.get(name) if name else None
    return entry.code if entry else None
