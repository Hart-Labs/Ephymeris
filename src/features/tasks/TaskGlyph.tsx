import { colorForIndex } from "@/features/analytics/view";
import { LINK_OPACITY_DIM, LINK_STROKE } from "@/components/chrome/constellationStyle";
import { seededRandom } from "@/lib/prng";
import type { TaskEntry } from "./types";

/**
 * A task's mark, derived from its id, so nothing is stored. Read off the task:
 *
 * one node per CONDITION, in the series ramp
 * concentric rings = STAGES
 * the arrangement = SELECTION MODE
 *
 * The seed only adds JITTER and never decides a count. Colours are `var(--…)` strings: the Tailwind
 * v4 scanner cannot see templated classes.
 */
export function TaskGlyph({
  task,
  size = 56,
  className = "",
}: {
  task: Pick<TaskEntry, "id" | "trials" | "stages" | "selectionMode" | "problems">;
  size?: number;
  className?: string;
}) {
  const random = seededRandom(task.id);
  const spin = random() * Math.PI * 2;

  // Rings read as the ramp's depth. Capped at the five stages the firmware
  // allows, and floored at one — a task always has a stage 0.
  const rings = Math.max(1, Math.min(task.stages, 5));
  // A card is 56px. Past eight the dots stop being countable and the glyph is
  // saying "many" either way, which is the honest reading.
  const count = Math.max(0, Math.min(task.trials, 8));

  /**
   * Anti-bias draws a SIDE first and then a type from it, so its conditions
   * are two opposed groups; a pool is one bag, evenly weighted until the
   * weights say otherwise. Weighted keeps the two groups and steps the radius
   * within each — sides, unequal shares. The arrangement says which without a
   * legend.
   */
  const sided = task.selectionMode === "antibias" || task.selectionMode === "weighted";
  const nodes = Array.from({ length: count }, (_, i) => {
    const wobble = 0.9 + random() * 0.2;
    const angle = sided
      ? // Two opposed arcs: even indices to one side, odd to the other.
        spin + (i % 2 === 0 ? -0.55 : Math.PI - 0.55) + Math.floor(i / 2) * 0.55
      : spin + (i / Math.max(1, count)) * Math.PI * 2;
    const radius =
      (task.selectionMode === "weighted" ? (Math.floor(i / 2) % 2 === 0 ? 34 : 24) : 34) *
      wobble;
    return {
      x: 50 + Math.cos(angle) * radius,
      y: 50 + Math.sin(angle) * radius,
      fill: colorForIndex(i),
    };
  });

  return (
    <svg
      viewBox="0 0 100 100"
      width={size}
      height={size}
      className={className}
      aria-hidden
      // A count, not a picture, for anyone reading the tree.
      data-conditions={task.trials}
    >
      {/* The ramp. Faint, and behind everything: it is the task's context, not
          its subject. */}
      {Array.from({ length: rings }, (_, i) => (
        <circle
          key={i}
          cx={50}
          cy={50}
          r={14 + i * 8}
          fill="none"
          stroke={
            // Status as state, never decoration — the one place this glyph
            // leaves the accent palette, and only on the outermost ring so a
            // healthy task never shows it at all.
            task.problems > 0 && i === rings - 1
              ? "var(--color-status-error)"
              : "var(--color-halo)"
          }
          strokeWidth={1}
          opacity={task.problems > 0 && i === rings - 1 ? 0.85 : 0.7}
        />
      ))}

      {/* The links, at the constellation's own dim weight: they are structure,
          and the conditions are the reading. */}
      {nodes.map((node, i) => {
        const next = nodes[(i + 1) % nodes.length];
        if (!next || nodes.length < 2) return null;
        return (
          <line
            key={`l${i}`}
            x1={node.x}
            y1={node.y}
            x2={next.x}
            y2={next.y}
            stroke={LINK_STROKE}
            strokeWidth={0.7}
            opacity={LINK_OPACITY_DIM}
          />
        );
      })}

      {nodes.map((node, i) => (
        <circle key={`n${i}`} cx={node.x} cy={node.y} r={4} fill={node.fill} />
      ))}

      {/* A task with no trial table yet. An empty ring reads as unfinished,
          which is exactly what it is — and a glyph that drew nothing would
          read as a loading state. */}
      {nodes.length === 0 && (
        <circle cx={50} cy={50} r={3} fill="var(--color-static)" opacity={0.5} />
      )}
    </svg>
  );
}
