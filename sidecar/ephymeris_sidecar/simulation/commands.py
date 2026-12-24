"""Simulating a task: the commands."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from .. import simulation
from ..taskdef.commands import definition_arg
from ..tasks.seed import new_trial_seed
from ..wire.commands import Handler
from ..wire.protocol import Cmd
from ..wire.server import Args

if TYPE_CHECKING:
    from ..app import Application


async def tasks_simulate(app: Application, args: Args) -> dict[str, Any]:
    definition = definition_arg(args)
    animal = simulation.Animal.from_json(args["animal"])
    seed = args.get("seed") or new_trial_seed()
    limit_ms = args.get("limitMs") or simulation.DEFAULT_LIMIT_MS
    simulation_allowed(app)
    async with app.simulation_gate:
        return await asyncio.to_thread(
            simulation.payload, definition, animal, seed, limit_ms=limit_ms
        )


async def tasks_stress_test(app: Application, args: Args) -> dict[str, Any]:
    definition = definition_arg(args)
    animals = [
        (str(entry["label"]), simulation.Animal.from_json(entry["animal"]))
        for entry in args["animals"]
    ]
    seeds = simulation.stress_seeds(
        args.get("seed") or new_trial_seed(), args.get("sessions") or simulation.DEFAULT_SESSIONS
    )
    simulation.check_stress(len(animals), len(seeds))
    limit_ms = args.get("limitMs") or simulation.DEFAULT_LIMIT_MS
    simulation_allowed(app)
    async with app.simulation_gate:
        return await asyncio.to_thread(
            simulation.stress_payload, definition, animals, seeds, limit_ms=limit_ms
        )


def simulation_allowed(app: Application) -> None:
    """A simulation is computation on this process's threads, which a
    running box's strobe writes must never wait behind: a scorer on a thread
    once held the GIL until a strobe's fsync took about 200 s (p99)."""
    if app.lifecycle is not None and app.lifecycle.writing:
        raise simulation.SimulationError(
            "A box is running. Simulate once its run has finished: the simulation "
            "would compete with the session being recorded."
        )


HANDLERS: dict[str, Handler] = {
    Cmd.TASKS_SIMULATE: tasks_simulate,
    Cmd.TASKS_STRESS_TEST: tasks_stress_test,
}
