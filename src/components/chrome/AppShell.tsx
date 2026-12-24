import {
  AnimatePresence,
  MotionConfig,
  PresenceContext,
  motion,
  usePresence,
} from "framer-motion";
import {
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  type ContextType,
  type ReactNode,
} from "react";
import { Outlet, useLocation, useOutlet } from "react-router";

import { ExportProgress } from "./ExportProgress";
import { Sidebar } from "./Sidebar";
import { Starfield } from "./Starfield";
import { SvgDefs } from "./SvgDefs";
import { Titlebar } from "./Titlebar";
import { ConstellationStageProvider } from "@/features/sky/SharedCanvas";
import { springSnappy } from "@/lib/motion";
import { useUpdateChecks } from "@/features/updates/store";
import { useReduceMotion } from "@/lib/useReduceMotion";

/**
 * Two-region layout: custom titlebar across the top, persistent sidebar on
 * the left, content on the right.
 *
 * **The sidebar floats over the content region rather than sitting beside it.**
 * Its glass is thin enough to read the sky through, which is only worth
 * anything if there is sky behind it — so the content region spans the full
 * width and the sidebar is an overlay on top of it. `main` carries a matching
 * left padding, so every ordinary in-flow route clears the sidebar without
 * knowing it exists; the three constellation views reach back underneath with a
 * negative offset on their sky layer alone (their chrome stays put). All three
 * numbers are the one `--spacing-sidebar` token.
 */
export function AppShell() {
  const reduceMotion = useReduceMotion();
  // Here because the shell outlives every route: the check runs at launch
  // whichever screen opens first.
  useUpdateChecks();

  return (
    <MotionConfig reducedMotion={reduceMotion ? "always" : "never"}>
      {/* One WebGL canvas for every constellation view, mounted here so it
          outlives route changes — the views adopt it in turn rather than each
          building (and tearing down) a renderer of their own
          (`constellation3d/SharedCanvas.tsx`). */}
      <ConstellationStageProvider>
        <div className="flex h-full flex-col bg-void">
          <SvgDefs />
          <Titlebar />
          <div className="relative min-h-0 flex-1">
            {/* Full-bleed, including behind the sidebar — the drifting 2D sky
                is the backdrop the sidebar's glass has to sit on when no
                constellation view is mounted. */}
            <Starfield />
            {/* overflow-x hidden explicitly: with only overflow-y set, CSS
                computes overflow-x to auto, and the route transition's small
                horizontal travel would flash a bottom scrollbar on every
                guided-flow step. It clips to the *padding* box, so a sky layer
                reaching left under the sidebar survives it. */}
            {/*
             * The scrollbar's track is always reserved. Otherwise a route transition pops one in
             * and out, which resizes the sky's renderer and moves the whole constellation.
             *
             * Reserved twice: `scrollbar-gutter` is ignored before Safari 18.2, and `overflow-y:
             * scroll` works everywhere.
             */}
            <main
              className="relative h-full overflow-x-hidden overflow-y-scroll pl-sidebar"
              style={{ scrollbarGutter: "stable" }}
            >
              <RouteTransition />
            </main>
            {/* Last, and above both: the overlay is what makes the sky read
                through the glass. */}
            <Sidebar />
            {/* Above every route, and outliving them: an export started on
                one tab is still reporting when the operator is on another. */}
            <ExportProgress />
          </div>
        </div>
      </ConstellationStageProvider>
    </MotionConfig>
  );
}

/**
 * The guided flow's steps slide in the direction of travel; everything else crossfades.
 *
 * **The page is never faded here, only moved**: the shared sky canvas lives in the active route's
 * subtree, so fading the page would blink the sky.
 *
 * **Every route must own its `exit`.** Without one it sits opaque over its successor.
 */

function RouteTransition() {
  const location = useLocation();
  // The element for the *current* match, captured per render. `<Outlet />`
  // reads live context, so an exiting copy of it would already be showing the
  // incoming page — the one thing a transition must not do.
  const outlet = useOutlet();
  const previousStep = useRef<number | null>(null);

  const step = flowStep(location.pathname);
  const from = previousStep.current;
  previousStep.current = step;

  // Direction only means something when both ends are in the flow.
  const direction = step !== null && from !== null ? Math.sign(step - from) : 0;
  const travel = direction * TRAVEL;

  return (
    // `popLayout`, never `wait`: `wait` holds the incoming page until the
    // outgoing one finishes exiting, so anything that stalls an exit animation
    // stalls navigation itself — the app would look broken rather than
    // unpolished. Here the new page mounts immediately and the old one is
    // lifted out of layout flow to leave, so a transition can slow down but
    // can never block.
    //
    <AnimatePresence mode="popLayout" initial={false}>
      <motion.div
        key={location.pathname}
        initial={{ x: travel }}
        animate={{ x: 0 }}
        // Travel only — never opacity. See the note above: the sky lives in this
        // subtree, and fading the page fades the constellation with it.
        exit={{ x: -travel }}
        // Deliberately only animatable values. The exiting page also has to
        // stop taking clicks — `popLayout` pins it absolutely, so it paints
        // *above* the page that replaced it and its `pointer-events-auto` tiles
        // would stay hit-testable while they fade. That belongs in CSS, off
        // framer's own `[data-motion-pop-id]` (`index.css`), rather than as a
        // non-animatable value smuggled into an animation target.
        transition={springSnappy}
        className="h-full"
      >
        <BoundedExit>{outlet ?? <Outlet />}</BoundedExit>
      </motion.div>
    </AnimatePresence>
  );
}

/**
 * The longest a leaving page may stay mounted, in ms. Every route's exit
 * settles in about 520 ms on `springPanel`, so this is over twice the
 * slowest real one. It only ever cuts short an exit that was not going to
 * finish.
 */
const EXIT_DEADLINE_MS = 1200;

type Presence = NonNullable<ContextType<typeof PresenceContext>>;

/**
 * **A leaving page always leaves**, when its own exits finish or at `EXIT_DEADLINE_MS`.
 *
 * `AnimatePresence` waits for every motion node inside to report, and two never do: a node that
 * mounts while its page is already leaving, and a nested `<AnimatePresence propagate>` with nothing
 * in it. Either would pin the page over every later one. So the page's nodes report to this scope,
 * which forwards one completion.
 */
function BoundedExit({ children }: { children: ReactNode }) {
  const route = useContext(PresenceContext);
  const [isPresent, safeToRemove] = usePresence();

  // The page's registered exits, by framer's node id: `true` once finished.
  const exits = useRef(new Map<string | number, boolean>()).current;
  const state = useRef({ present: isPresent, released: false, release: safeToRemove });

  // Written during render, not in an effect: children start their exits in
  // their own layout effects, which run *before* this component's, so an effect
  // here would hand them last render's presence.
  useMemo(() => {
    state.current.present = isPresent;
    state.current.released = false;
    // A presence flip restarts every exit, the way `PresenceChild` does.
    for (const id of exits.keys()) exits.set(id, false);
  }, [isPresent, exits]);
  useLayoutEffect(() => {
    state.current.release = safeToRemove;
  });

  const scope = useMemo((): Presence | null => {
    if (!route) return null;
    const leave = () => {
      const s = state.current;
      if (s.present || s.released) return;
      s.released = true;
      s.release?.();
    };
    const settle = () => {
      for (const done of exits.values()) if (!done) return;
      leave();
    };
    return {
      ...route,
      onExitComplete: (id) => {
        exits.set(id, true);
        settle();
      },
      register: (id) => {
        exits.set(id, !state.current.present);
        return () => {
          exits.delete(id);
          settle();
        };
      },
    };
  }, [route, exits]);

  useEffect(() => {
    const s = state.current;
    if (isPresent || s.released) return;
    // Nothing on the page has an exit: leave now, as `PresenceChild` would.
    if (![...exits.values()].includes(false)) {
      s.released = true;
      s.release?.();
      return;
    }
    const timer = setTimeout(() => {
      if (s.present || s.released) return;
      if (import.meta.env.DEV) {
        console.warn(
          `A page's exit did not finish within ${EXIT_DEADLINE_MS} ms; removing it anyway (AppShell's BoundedExit).`,
        );
      }
      s.released = true;
      s.release?.();
    }, EXIT_DEADLINE_MS);
    return () => clearTimeout(timer);
  }, [isPresent, exits]);

  if (!scope) return children;
  return <PresenceContext.Provider value={scope}>{children}</PresenceContext.Provider>;
}

/** How far a step slides, in px. Small on purpose — this is a hint of travel,
 *  not a carousel. */
const TRAVEL = 26;

/**
 * Where a path sits in the guided sequence, or null if it isn't part of it.
 * Analytics is the flow's last step, so ending a session
 * travels forward into it rather than cutting.
 */
function flowStep(pathname: string): number | null {
  // The Dashboard is the flow's start now that /launch is retired —
  // its hero CTA and session dock are where every session journey begins.
  if (pathname === "/") return 0;
  if (pathname === "/session/new") return 1;
  if (/^\/session\/[^/]+\/mapping$/.test(pathname)) return 2;
  // A recording session's extra step. Fractional
  // so the steps either side keep their numbers — what matters is only the
  // ORDER, which decides which way a transition travels.
  if (/^\/session\/[^/]+\/recording$/.test(pathname)) return 2.5;
  if (/^\/session\/[^/]+\/control$/.test(pathname)) return 3;
  if (pathname === "/analytics") return 4;
  return null;
}
