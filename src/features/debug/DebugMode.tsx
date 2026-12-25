import { AnimatePresence, motion, useIsPresent } from "framer-motion";
import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";

import { DebugConstellation } from "./DebugConstellation";
import { NodeDetail, PANEL_WIDTH, PANEL_WIDTH_WIDE } from "./NodeDetail";
import { SidecarStatusPill } from "@/components/common/SidecarStatusPill";
import { springPanel } from "@/lib/motion";
import { setRigSelection, useRigSelection } from "@/features/sky/viewMemory";
import { useDeparture } from "@/lib/nav/departure";
import { useBoundBoxes, useSettings } from "@/features/settings/context";
import { useSidecar } from "@/lib/ws/context";

/**
 * Debug: the Dashboard's sky with the camera flown in and one box's utilities docked over it. **Not
 * a destination of its own**: the only way in is to select a box, and leaving goes back to the
 * Dashboard.
 *
 * Selection lives in the shared rig view-memory, not the URL. Mounting triggers a sketch rescan.
 */

/** The sidebar's width in px — keep in sync with `--spacing-sidebar`. The
 *  scene canvas reaches under the sidebar's glass, so the visible strip of
 *  sky starts at its right edge. */
const SIDEBAR_PX = 200;
/** `NodeDetail`'s `right-4` inset — part of the chrome the panel occupies. */
const PANEL_INSET_PX = 16;

export function DebugMode() {
  const navigate = useNavigate();
  const { status } = useSidecar();
  const { refreshSketches } = useSettings();
  const refreshedRef = useRef(false);
  // Selection is the *rig's*, not this route's (`viewMemory.ts`): the
  // Dashboard browses the same sky, and a box selected there should still be
  // the subject here — that continuity is the point of sharing the scene.
  const selected = useRigSelection();
  const setSelected = setRigSelection;
  // Held here rather than inside `NodeDetail`, which is keyed by box and so
  // remounts on every selection: a utility sketch's controls need the wide
  // panel on box 2 for the same reason they needed it on box 1, and having to
  // re-widen it each time is the kind of small friction that reads as a bug.
  const [wide, setWide] = useState(false);

  useEffect(() => {
    if (status === "connected" && !refreshedRef.current) {
      refreshedRef.current = true;
      void refreshSketches();
    }
  }, [status, refreshSketches]);

  const boundBoxes = useBoundBoxes();

  // A box can be unbound on the Rig tab while its detail view is open elsewhere.
  useEffect(() => {
    if (selected !== null && !boundBoxes.includes(selected)) setSelected(null);
  }, [selected, boundBoxes]);

  /*
   * **With no box selected, this route is the Dashboard.** All four exits funnel through the shared
   * rig selection.
   *
   * Guarded on still *being* on `/debug`: transitions overlap mounts, and the Dashboard clears the
   * selection on arrival, which would fire this from an unmounting Debug.
   */
  const { pathname } = useLocation();
  useEffect(() => {
    if (selected === null && pathname === "/debug") navigate("/", { replace: true });
  }, [selected, pathname, navigate]);

  /*
   * **A sidebar click leaves the same way Back does** (`lib/nav/departure.ts`). The redirect above
   * does not race it: React batches the clear and the navigation, so `pathname` is already the
   * destination.
   */
  useDeparture(useCallback(() => setRigSelection(null), []));

  // False once this route is leaving; the panel leaves with it (below).
  const routePresent = useIsPresent();

  return (
    // The same scaffold as the Dashboard, on purpose: the sky fills the whole
    // content area and everything else floats over it. Sharing the geometry is
    // what makes Dashboard → Debug seamless — the two views hand the one shared
    // canvas (`SharedCanvas.tsx`) a *pixel-identical* rectangle, so the handoff
    // needs no resize, no aspect change and no reflow. The previous layout (a
    // flex column sizing the canvas to the leftover height) gave it a different
    // rectangle in each view, and resizing the renderer mid-navigation was the
    // jitter this replaced.
    // No `overflow-hidden`: it would clip the shared canvas back out of the
    // strip it reaches under the sidebar (`Scene.tsx`).
    <div className="relative h-full">
      {/* The sky — outside the entrance animation, for the same reason the
          Dashboard's is: the shared canvas lives in this element, so fading the
          view in would fade the constellation the Dashboard just handed over.
          Only the chrome below animates. */}
      <div className="absolute inset-0">
        <DebugConstellation
          selected={selected}
          onSelect={setSelected}
          // Centre the focused star in the strip between the sidebar's glass
          // and the docked panel: half the difference between the right-docked
          // chrome (panel + inset) and the left chrome (sidebar). Follows the
          // wide toggle, so widening re-composes the frame on the same ease.
          frameShift={
            ((wide ? PANEL_WIDTH_WIDE : PANEL_WIDTH) + PANEL_INSET_PX - SIDEBAR_PX) / 2
          }
        />
      </div>

      {/* Header overlay, on the title grid the Dashboard and Mission Control
          share: 32px in, 28px down. Owns its own exit because the route stops
          fading the page between here and the Dashboard (`AppShell`). */}
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        transition={springPanel}
        className="pointer-events-none absolute left-8 right-4 top-7 flex items-start justify-between gap-4"
      >
        <div className="min-w-0">
          <h1 className="font-display text-[22px] text-starlight">Debug</h1>
        </div>
        <span className="pointer-events-auto shrink-0">
          <SidecarStatusPill status={status} />
        </span>
      </motion.div>

      {/* No empty state: an unselected Debug redirects to the Dashboard above,
          and an unbound rig can never have a selection to arrive with. The
          Dashboard's Rig tile is where a rig with nothing bound gets told so,
          and where it gets the Config link to fix it.

          A nested `AnimatePresence` starts its own presence scope, so the panel
          has to be told the route is leaving, or it sits opaque until the
          route's other exits settle and then vanishes in one frame. It is told
          by dropping out of its own presence along with the route, which runs
          its slide-out there. Not `propagate`: that makes the route wait on
          this scope, and an empty scope (no box open, which is every Back)
          never reports done, so the route never left (`AppShell`'s
          `BoundedExit`). */}
      <AnimatePresence>
        {selected !== null && routePresent && (
          <NodeDetail
            key={selected}
            box={selected}
            onBack={() => setSelected(null)}
            wide={wide}
            onToggleWide={() => setWide((current) => !current)}
          />
        )}
      </AnimatePresence>
    </div>
  );
}
