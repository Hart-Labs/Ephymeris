import { motion } from "framer-motion";
import type { ReactNode } from "react";

/**
 * Reveals SVG children left to right by wiping a clip rectangle across them.
 *
 * **Use this instead of Framer Motion's `pathLength`.** Its dash is measured in user space but
 * painted in screen space under `non-scaling-stroke`, so any chart scaled up settles as
 * disconnected chunks. A wipe also advances uniformly in x and works with `stroke-dasharray`.
 */
export function DrawOn({
  viewBox,
  seen = true,
  duration = 0.9,
  delay = 0,
  children,
}: {
  /** The host SVG's viewBox, as `[minX, minY, width, height]`. */
  viewBox: [number, number, number, number];
  /** When false the wipe holds closed, waiting to be seen. */
  seen?: boolean;
  duration?: number;
  delay?: number;
  children: ReactNode;
}) {
  const [minX, minY, width, height] = viewBox;
  // Overscanned vertically so the moving right edge is the only thing that ever
  // cuts. Two jobs: a stroke sitting on y=0 or y=1 is half outside the viewBox
  // and a tight clip would shave it, and this rect is also what fixes the
  // reference box the percentages below resolve against — `clip-path` on an
  // SVG group measures the group's own bounding box, so without it the wipe
  // would span whatever the data happened to occupy rather than the full plot,
  // and the marks' `x * duration` delays would drift out of step with it.
  const pad = height;

  return (
    // A CSS `clip-path` on the group, rather than an SVG `<clipPath>` holding
    // an animated rect: Framer Motion drives that rect to about 4% of its
    // travel and stops, because nothing inside `<defs>` is rendered and it also
    // overwrites any `transform-origin` you set with its own `50% 50%`. This
    // animates an ordinary CSS property on an ordinary rendered element, which
    // has neither problem and needs no generated id.
    <motion.g
      initial={{ clipPath: "inset(0 100% 0 0)" }}
      animate={{ clipPath: seen ? "inset(0 0% 0 0)" : "inset(0 100% 0 0)" }}
      transition={{ duration, delay, ease: "easeOut" }}
    >
      <rect
        x={minX}
        y={minY - pad}
        width={width}
        height={height + pad * 2}
        fill="none"
        stroke="none"
        pointerEvents="none"
      />
      {children}
    </motion.g>
  );
}
