import { useMemo } from "react";

import { GL } from "@/components/chrome/constellationStyle";
import {
  ConstellationScene,
  type SceneLink,
  type SceneNode,
} from "@/features/sky/Scene";
import { StellarSurface } from "@/features/sky/StellarSurface";
import { useRigSky } from "@/features/sky/useRigSky";
import { assignShips } from "@/features/sky/ships";

/**
 * The 3D constellation of a session: **the rig's own asterism**, through `useRigSky`. An animal
 * stands on its box's star; one with **no** box gets no star; unoccupied stars are faint.
 *
 * A star whose box is `IN_SESSION` is lit and clickable, and **its temperature is that animal's
 * pooled rolling accuracy** (`starSurface.ts`).
 */

export interface ConstellationAnimal {
  animalId: string;
  name: string;
  /** True only while that animal's box is actually `IN_SESSION`. */
  lit: boolean;
  /** Pooled rolling accuracy, or null before anything has scored. */
  accuracy?: number | null;
  /** The box this animal is mapped to, when it has one. */
  box?: number | null;
  /** Home-cage number — cagemates share one ship (`ships.ts`). */
  cage?: number | null;
  /** Most recent recorded run, for anchoring a parked cage-ship. */
  lastRunAt?: string | null;
  lastRunBox?: number | null;
}

export function Constellation3D({
  cohortId,
  animals,
  focusedId,
  onFocus,
  frameShift = 0,
}: {
  cohortId: string;
  animals: ConstellationAnimal[];
  focusedId: string | null;
  onFocus: (animalId: string | null) => void;
  /**
   * Where the focused star should sit, in px left of centre — Mission
   * Control's own panel geometry, published through to the camera
   * (`SceneIntent`).
   */
  frameShift?: number;
}) {
  // The rig's own sky, resolved the one way every view resolves it
  // (`useRigSky`). An animal stands on its box's star; an animal with no box in
  // this round has no star at all, because the sky is the rig.
  const occupants = useMemo(
    () => animals.map((a) => ({ occupantId: a.animalId, box: a.box ?? null })),
    [animals],
  );
  const sky = useRigSky(occupants);

  const byId = useMemo(() => new Map(animals.map((a) => [a.animalId, a])), [animals]);

  // Cagemates share one ship, and the ship orbits the box of its running —
  // else most recently ran — crew member (`ships.ts`). Unconditional now that a
  // star is always the box: a ship says "this cage lives here", which only meant
  // anything once the star stopped being the animal itself. (It used to stand
  // down in the seeded fallback, where a craft would have orbited its own
  // namesake and just repeated the nameplate.)
  const ships = useMemo(
    () =>
      assignShips(
        animals.map((a) => ({
          id: a.animalId,
          name: a.name,
          // This view only ever holds one cohort, so it cannot collide on
          // its own — but the key format is shared, and a crew must get the
          // same id here as it does in the rig views or the same cage would
          // seed a different orbit in each.
          cohortId,
          cage: a.cage ?? null,
          box: a.box ?? null,
          running: a.lit,
          lastRunAt: a.lastRunAt ?? null,
          lastRunBox: a.lastRunBox ?? null,
        })),
      ),
    [animals, cohortId],
  );

  const nodes: SceneNode[] = sky.points.map((point) => {
    if (point.occupantId === null) {
      return {
        id: `star-${point.star}`,
        position: point.position,
        radius: point.radius,
        active: false,
        body: <EmptyStar radius={point.radius} />,
      };
    }
    const animal = byId.get(point.occupantId);
    const lit = animal?.lit ?? false;
    return {
      id: point.occupantId,
      position: point.position,
      radius: point.radius,
      active: lit,
      name: animal?.name ?? "",
      badge: animal?.box ?? null,
      // The cage-ships whose anchor rule chose this box ride in orbit around
      // its star, each tagged with its whole crew — a running crew orbits and
      // strobes, a parked one holds its bearing (`Orbiters.tsx`, `ships.ts`).
      orbiters: point.box === null ? undefined : ships.get(point.box),
      /*
       * **A star is a star whether or not it is recording.** An idle box is dimmed and frozen, as
       * in Debug, so navigating between the two views never changes what the star *is*.
       */
      body: (
        <StellarSurface
          radius={point.radius}
          accuracy={animal?.accuracy ?? null}
          churn={lit}
          dim={!lit}
          // **The box, not the animal.** A star is the box in every view now, so
          // its rotation belongs to the box too — seeded on the occupant, box 3
          // turned one way with an animal on it here and another as itself in
          // Debug, and the spin visibly re-seeded on every navigation between
          // them. The same reasoning `buildSky` applies to radius.
          seed={point.box === null ? undefined : `box:${point.box}`}
        />
      ),
    };
  });

  const links: SceneLink[] = sky.links.map(([a, b]) => ({
    a,
    b,
    live: (nodes[a]?.active ?? false) && (nodes[b]?.active ?? false),
  }));

  return (
    <ConstellationScene
      nodes={nodes}
      links={links}
      focusedId={focusedId}
      onFocus={onFocus}
      frameShift={frameShift}
      /*
       * No camera key: the camera is one permanent object (`Scene.tsx`) that stays where the last
       * view left it. Focus is this view's own state, separate from `rigSelection`, so a focused
       * box never leaks in as a focused animal.
       */
    />
  );
}

/**
 * An unoccupied star of the chosen asterism — a box that isn't in this round,
 * or a star the rig has no box for at all.
 *
 * Drawn rather than omitted because the asterism is the subject: a two-box rig
 * would otherwise render as two dots and a line, and the constellation the
 * operator picked in Box Setup would be invisible in the one view that is
 * mostly constellation. Kept markedly fainter and smaller than any animal's
 * star so it never competes with the data — it is scenery, and inert.
 */
function EmptyStar({ radius }: { radius: number }) {
  return (
    <mesh>
      <sphereGeometry args={[radius, 12, 12]} />
      <meshBasicMaterial color={GL.halo} transparent opacity={0.55} />
    </mesh>
  );
}

