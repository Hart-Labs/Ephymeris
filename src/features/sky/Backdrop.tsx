import { useReduceMotion } from "@/lib/useReduceMotion";
import { useWindowFocus } from "@/lib/useWindowFocus";

import { DriftField } from "./DriftField";
import { FarSky } from "./FarSky";
import { SkyEvents } from "./SkyEvents";

/**
 * The deep-sky backdrop behind every route, in three depths: the far sky (`FarSky`), which never
 * drifts, mid-field stars and near motes. Meteors and supernovae are `SkyEvents`.
 *
 * It is **deterministic**, seeded through `mulberry32`, and **behind the data**: nothing here
 * occludes a star an operator is reading (`DRIFT_CLEARANCE`, `depthWrite` off, negative
 * `renderOrder`). It holds when the window loses focus and under reduced motion.
 */

/** One backdrop seed — change it and a different (equally permanent) sky. */
const SKY_SEED = 0xa57e21;

/** Where `SkyEvents` stages meteors and novae — outside the drift clearance. */
const EVENT_SHELL_NEAR = 58;
const EVENT_SHELL_FAR = 92;

/* Layer sizes as module constants: `DriftField` rebuilds its buffer when a
 * prop's identity changes, so an inline array would rebuild it every render. */
const MID_SIZES: [number, number] = [0.3, 0.7];
const NEAR_SIZES: [number, number] = [0.35, 0.7];

export function SceneBackdrop() {
  const reduceMotion = useReduceMotion();
  const focused = useWindowFocus();
  const still = reduceMotion || !focused;

  return (
    <group>
      <FarSky seed={SKY_SEED} still={still} />
      {/* Mid-field: stellar-class tints, a gentle twinkle, out to ~200. */}
      <DriftField
        seed={SKY_SEED ^ 0x3c}
        count={4000}
        size={400}
        sizeRange={MID_SIZES}
        gain={0.9}
        twinkle={0.4}
        renderOrder={-5}
        still={still}
      />
      {/* Near motes: dust, not stars — one pale tint, steady, faint. A
          smaller box keeps them dense where they are nearest. */}
      <DriftField
        seed={SKY_SEED ^ 0x2d}
        count={3200}
        size={280}
        sizeRange={NEAR_SIZES}
        gain={0.5}
        twinkle={0}
        tint="#d8d4ea"
        renderOrder={-4}
        still={still}
      />
      <SkyEvents
        seed={SKY_SEED}
        shellNear={EVENT_SHELL_NEAR}
        shellFar={EVENT_SHELL_FAR}
        paused={!focused}
      />
    </group>
  );
}
