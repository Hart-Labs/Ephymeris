import { Canvas } from "@react-three/fiber";
import { useIsPresent } from "framer-motion";
import {
  createContext,
  useContext,
  useLayoutEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

import { SceneBackdrop } from "./Backdrop";
import { CameraRig, SceneControls } from "./CameraRig";
import { ProgramWarmth } from "./ProgramWarmth";

/**
 * The shared constellation stage: **one** WebGL canvas for the whole app. The active view *adopts*
 * its host `<div>` (`appendChild`: a reparented `<canvas>` keeps its GL context and listeners).
 *
 * - **Last attach wins.** Route transitions overlap mounts, so the outgoing view's release becomes
 *   a no-op.
 * - **The backdrop lives here, not in the views**, so it survives every navigation.
 * - **A genuine release must not happen.** It disposes every material and recompiles every shader,
 *   so every route mounts a constellation (`SkyBackdrop`).
 */

/** What a view holds while it owns the stage. Opaque outside this module. */
export interface StageToken {
  id: number;
}

interface StageSnapshot {
  /** The active view's scene graph, rendered inside the shared canvas. */
  content: ReactNode;
  /** Whether any view currently owns the stage — drives the frameloop. */
  attached: boolean;
  /** Once true, the canvas exists forever; false means never yet needed. */
  everAttached: boolean;
  /** The owner has parked the frameloop while it keeps the stage. */
  paused: boolean;
}

export class ConstellationStage {
  /** The movable home of the canvas. Styled once; adopted by tracking divs. */
  readonly host: HTMLDivElement;

  private current: StageToken | null = null;
  private nextId = 1;
  private snapshot: StageSnapshot = {
    content: null,
    attached: false,
    everAttached: false,
    paused: false,
  };
  private listeners = new Set<() => void>();

  constructor() {
    this.host = document.createElement("div");
    this.host.style.position = "absolute";
    this.host.style.inset = "0";
  }

  /**
   * Adopt the stage into `container`, with the scene graph it should render.
   *
   * **`content` must not be deferred to `setContent`**: an empty stage has no `CameraRig`, so the
   * canvas would draw the previous view's pose until the content arrived.
   */
  acquire(container: HTMLElement, content: ReactNode, paused = false): StageToken {
    const token: StageToken = { id: this.nextId++ };
    this.current = token;
    container.appendChild(this.host);
    this.update({ attached: true, everAttached: true, content, paused });
    return token;
  }

  /** Park or resume the frameloop — only honoured for the owner. */
  setPaused(token: StageToken, paused: boolean): void {
    if (this.current !== token || this.snapshot.paused === paused) return;
    this.update({ paused });
  }

  /** Render `content` inside the canvas — only honoured for the owner. */
  setContent(token: StageToken, content: ReactNode): void {
    if (this.current !== token) return;
    this.update({ content });
  }

  /** Give the stage up. A no-op unless `token` still owns it (see steal). */
  release(token: StageToken): void {
    if (this.current !== token) return;
    this.current = null;
    this.host.remove();
    this.update({ content: null, attached: false, paused: false });
  }

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  getSnapshot = (): StageSnapshot => this.snapshot;

  private update(patch: Partial<StageSnapshot>): void {
    this.snapshot = { ...this.snapshot, ...patch };
    for (const listener of this.listeners) listener();
  }
}

const StageContext = createContext<ConstellationStage | null>(null);

export function useConstellationStage(): ConstellationStage {
  const stage = useContext(StageContext);
  if (!stage) {
    throw new Error(
      "constellation views must be used inside <ConstellationStageProvider>",
    );
  }
  return stage;
}

/**
 * A view's half of the handoff. Returns a ref callback for the tracking
 * element; while that element is mounted, the stage lives inside it and
 * renders `content`. Attach/steal/release are layout effects, so the canvas
 * has moved before the frame paints. `paused` parks the frameloop while this
 * view still owns the stage.
 */
export function useConstellationView(
  content: ReactNode,
  paused = false,
): (el: HTMLDivElement | null) => void {
  const stage = useConstellationStage();
  const [container, setContainer] = useState<HTMLDivElement | null>(null);
  const token = useRef<StageToken | null>(null);

  // The live content, so `acquire` below can attach *with* it. Read through a
  // ref rather than taken as a dependency: the acquire effect must fire on
  // gaining the container and nothing else, or every render would re-steal the
  // stage from itself.
  const contentRef = useRef(content);
  contentRef.current = content;
  const pausedRef = useRef(paused);
  pausedRef.current = paused;

  useLayoutEffect(() => {
    if (!container) return;
    token.current = stage.acquire(container, contentRef.current, pausedRef.current);
    return () => {
      if (token.current) stage.release(token.current);
      token.current = null;
    };
  }, [stage, container]);

  const isPresent = useIsPresent();
  const wasPresent = useRef(isPresent);
  useLayoutEffect(() => {
    const returned = isPresent && !wasPresent.current;
    wasPresent.current = isPresent;
    if (returned && container) {
      token.current = stage.acquire(container, contentRef.current, pausedRef.current);
    }
  }, [stage, container, isPresent]);

  // Every render, after the acquire above on the first one: the content
  // closes over the view's live props (nodes, focus callbacks), so it must be
  // re-tunnelled whenever the view renders.
  useLayoutEffect(() => {
    if (token.current) stage.setContent(token.current, content);
  });

  useLayoutEffect(() => {
    if (token.current) stage.setPaused(token.current, paused);
  }, [stage, paused]);

  return setContainer;
}

/**
 * Fades the canvas (and the nameplates portalled into its wrapper) out over
 * its last few dozen pixels on every side. Two gradients intersected rather
 * than one radial: a radial mask would hollow out the corners of a wide
 * frame, and the fade must hug the rectangle the scene actually occupies.
 */
const EDGE_FADE_MASK = [
  "linear-gradient(to right, transparent, black 56px, black calc(100% - 56px), transparent)",
  "linear-gradient(to bottom, transparent, black 44px, black calc(100% - 44px), transparent)",
].join(", ");

/**
 * Mount once, above everything that might show a constellation. Renders the
 * children untouched plus the stage's canvas, portalled into the movable host.
 */
export function ConstellationStageProvider({
  children,
}: {
  children: ReactNode;
}) {
  const [stage] = useState(() => new ConstellationStage());
  return (
    <StageContext.Provider value={stage}>
      {children}
      <StageCanvas stage={stage} />
    </StageContext.Provider>
  );
}

function StageCanvas({ stage }: { stage: ConstellationStage }) {
  const snapshot = useSyncExternalStore(stage.subscribe, stage.getSnapshot);

  // No view has ever wanted the stage — don't build a GL context on spec.
  if (!snapshot.everAttached) return null;

  return createPortal(
    <Canvas
      // The camera is shared across views; each view's CameraRig places it on
      // mount (Scene.tsx), so only the lens is configured here.
      camera={{ fov: 45 }}
      dpr={[1, 2]}
      // Parked, not unmounted, while no view owns the stage or its owner has
      // paused it: the context and every compiled program stay warm.
      frameloop={snapshot.attached && !snapshot.paused ? "always" : "never"}
      // Transparent, deliberately: the scene composites over the app's own
      // Void background and drifting 2D starfield, so the browser reads as a
      // window onto the app's sky rather than a separate framed tile. The
      // mask below fades the canvas out at its edges for the same reason —
      // in-scene backdrop stars must dissolve into the page, not hit a wall.
      gl={{ antialias: true, alpha: true }}
      style={{
        maskImage: EDGE_FADE_MASK,
        maskComposite: "intersect",
        WebkitMaskImage: EDGE_FADE_MASK,
        WebkitMaskComposite: "source-in",
      }}
    >
      {/* Permanent scenery: identical in every view, and expensive to build —
          seeded point fields and painted nebula textures. Living beside the
          swapped content, it survives every navigation. */}
      <SceneBackdrop />

      {/* Permanent for a different reason: it holds the cohort browser's shader
          programs compiled, so that route never links them on entry. */}
      <ProgramWarmth />

      {/* **The camera and its controls are permanent too**, and for a stronger
          reason than cost. Mounted inside the swapped content, the camera was a
          baton — claimed, banked, restored — whose correctness depended on how
          mounts and unmounts interleaved across this portal, i.e. across two
          reconcilers. Four attempts to stop it snapping on a sidebar round trip
          each fixed something real and none fixed that, because each was a
          prediction about that interleaving. Here there is nothing to hand over:
          views declare a subject (`sceneIntent.ts`) and the camera reacts. */}
      <CameraRig />
      <SceneControls />

      {snapshot.content}
    </Canvas>,
    stage.host,
  );
}
