import { useInView } from "framer-motion";
import { useRef } from "react";

import { useIsReport } from "@/features/analytics/report/context";

/**
 * Arms a panel's draw-on reveal once it is on screen, and plays it once. To replay for new data,
 * key the component that owns this hook on its `revealKey`.
 *
 * **Fails open**: panels gate their *data* on this, so a gate that never arms would leave a blank
 * chart. A report sheet, laid out off-screen, forces it for the same reason.
 */
/**
 * Seconds a **highlight** reveal takes — one animal's line tracing itself in
 * session order when its row is hovered.
 *
 * Deliberately slower than a panel's own arrival reveal. Those two animations
 * answer different questions. A panel reveal runs once when a dashboard opens,
 * against every animal at once, and its job is to say what the x axis means
 * before getting out of the way — dawdling there delays reading. A highlight
 * reveal is a deliberate act of inspection: the reader has picked one animal
 * and wants to follow its history session by session, which is something you
 * can only do at a pace that lets the eye keep up.
 */
export const HIGHLIGHT_DRAW = 1.6;

export function useRevealOnView() {
  const ref = useRef<HTMLDivElement | null>(null);
  const observable = typeof IntersectionObserver !== "undefined";
  // Called unconditionally, above the early return: hook order is fixed, and
  // `useInView` below must run on every render whatever the answer here is.
  const isReport = useIsReport();
  // Armed by a margin, not by a visible *fraction*: a fraction is measured
  // against the panel's own height, so a tall one — a stack of twenty
  // animals — could need more of itself on screen than the viewport can hold
  // and would never arm. Pulling the viewport's bottom edge up instead means
  // "a strip of this panel has genuinely cleared the fold", whatever its size.
  const inView = useInView(ref, { once: true, margin: "0px 0px -80px 0px" });
  return { ref, seen: isReport || !observable ? true : inView };
}
