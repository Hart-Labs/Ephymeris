import { useMemo, useRef } from "react";

import { resolveLayout } from "@/components/chrome/ConstellationStatus";
import { buildSky, type Sky, type SkyOccupant } from "@/features/sessions/stars";
import { useBoundBoxes, useSettings } from "@/features/settings/context";

/**
 * The rig's sky, built the one way. **Every 3D view of the constellation goes through here**,
 * because they share one camera and must place every star identically: the same layout, the same
 * seed (it sets per-star depth) and the same occupant→box mapping.
 */
export function useRigSky(occupants: SkyOccupant[]): Sky {
  const { settings } = useSettings();
  const bound = useBoundBoxes();

  // Reconciled against *bound* boxes, not the caller's occupants: a box's star
  // is a property of the rig, so it must not move because a session's group only
  // runs three of the six.
  const layout = useMemo(
    () => resolveLayout(settings.constellation, settings.constellationSlots, bound),
    [settings.constellation, settings.constellationSlots, bound],
  );
  const seed = settings.constellation ?? LEGACY_SEED;

  /*
   * Keyed on placement alone, deliberately.
   *
   * Mission Control rebuilds its occupant list on every telemetry batch — star
   * temperature rides on it, at the sidecar's 20 Hz — and nothing in a
   * temperature moves a star. Rebuilding the sky at that rate would churn a
   * `BufferGeometry` per link per frame and, far worse, retrigger the camera
   * rig: the view would snap back to the overview several times a second, which
   * makes orbiting and panning both useless.
   */
  const placementKey = occupants.map((o) => `${o.occupantId}:${o.box ?? ""}`).join("|");
  const occupantsRef = useRef(occupants);
  occupantsRef.current = occupants;

  return useMemo(
    () => buildSky(occupantsRef.current, layout, seed),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [placementKey, layout, seed],
  );
}

/** Seed for an install that never chose a constellation and draws
 *  `legacyLayout`. A literal, not `""` — an empty seed reads as "no seed" at a
 *  glance and invites someone to pass a different falsy stand-in. */
const LEGACY_SEED = "legacy";
