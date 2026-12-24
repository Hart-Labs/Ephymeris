import { DebugConstellation } from "@/features/debug/DebugConstellation";

/**
 * The rig's sky, as scenery, behind every route that isn't browsing it. Inert:
 * `interactive={false}`.
 *
 * **Every route must mount a constellation.** A route without one releases the shared canvas, which
 * tears the scene down; coming back then recompiles every shader and makes the camera jump.
 *
 * For a plain background, cover this with an opaque layer and pass `paused`. **Never at `opacity:
 * 0`**: the next route blocks for 0.2–0.5 s bringing it back (`sky.test.ts`).
 */
export function SkyBackdrop({
  opacity = 1,
  paused = false,
}: {
  opacity?: number;
  /**
   * The route has covered the sky with an opaque layer of its own: park the
   * frameloop, which keeps the canvas and its last frame (`SharedCanvas`).
   */
  paused?: boolean;
}) {
  return (
    /*
     * **Must not sit inside the route's entrance animation.** The shared canvas
     * physically lives in this element, so a view-level opacity animation fades
     * the constellation with the chrome — and since every route now shows the
     * same sky, that made it blink out and back on every arrival. Chrome
     * crossfades, sky holds still.
     */
    <div className="absolute inset-0" style={{ opacity }}>
      <DebugConstellation
        selected={null}
        docksPanel={false}
        interactive={false}
        paused={paused}
        onSelect={NO_SELECTION}
      />
    </div>
  );
}

/** Stable identity, so the scene isn't handed a new callback every render. */
const NO_SELECTION = (): void => {};

/**
 * How far the sky is turned down behind a screen that is mostly data.
 *
 * Ambient motion must never compete with live data
 * collection. A drifting nebula behind a learning curve is exactly that, so
 * Analytics and the cohort editor keep the sky as texture rather than as
 * subject — present enough that the app is one continuous scene, faint enough
 * that nothing moves under a chart the operator is reading.
 */
export const DENSE_SKY_OPACITY = 0.35;
