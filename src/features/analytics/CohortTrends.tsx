import { useMemo } from "react";

import { AccuracyTrend } from "./AccuracyTrend";
import { AnimalRail } from "./AnimalRail";
import { EffortTrend } from "./EffortTrend";
import { OutcomeMix } from "./OutcomeMix";
import { StrategySpace } from "./StrategySpace";
import { TaskStrip } from "./TaskStrip";
import type { AnalyticsSummary } from "./types";
import { sessionOutcomePoints, taskLabels } from "./view";

/**
 * The cohort compared with itself over time: one layout for the dashboard and its PNG sheet.
 *
 * **The task strip and the accuracy trend stay one column**: they share x slots, so a session must
 * sit directly above itself. `sheet` swaps responsive grids for fixed ones, because breakpoints
 * measure the window.
 */
export function CohortTrends({
  summary,
  colors,
  revealKey,
  sheet = false,
}: {
  summary: AnalyticsSummary;
  colors: Map<string, string>;
  revealKey: string;
  sheet?: boolean;
}) {
  const points = useMemo(() => sessionOutcomePoints(summary), [summary]);
  const labels = useMemo(() => taskLabels(summary), [summary]);

  return (
    <div className="flex flex-col gap-3">
      <div
        className={
          sheet
            ? "grid grid-cols-[224px_340px_minmax(0,1fr)] items-start gap-3"
            : "grid grid-cols-1 gap-3 xl:grid-cols-[208px_minmax(240px,280px)_minmax(0,1fr)] 2xl:grid-cols-[224px_minmax(300px,360px)_minmax(0,1fr)] xl:items-start"
        }
      >
        {/* Stretches to the row so the capped rail has a height to cap
            against (`AnimalRail`'s `scroll`). */}
        <div className={sheet ? "" : "xl:relative xl:self-stretch"}>
          <AnimalRail summary={summary} colors={colors} scroll={sheet ? false : "xl"} />
        </div>
        {/* Stacked, the plane would grow as wide as the page and as tall; it
            keeps a square's worth of width instead. */}
        <div className={sheet ? "min-w-0" : "w-full max-w-[420px] min-w-0 xl:max-w-none"}>
          <StrategySpace summary={summary} colors={colors} />
        </div>
        <div className="flex min-w-0 flex-col gap-3">
          <TaskStrip points={points} labels={labels} />
          <AccuracyTrend summary={summary} colors={colors} revealKey={revealKey} />
        </div>
      </div>
      <div className={sheet ? "grid grid-cols-2 gap-3" : "grid min-w-0 grid-cols-1 gap-3 xl:grid-cols-2"}>
        <EffortTrend summary={summary} revealKey={revealKey} />
        <OutcomeMix summary={summary} revealKey={revealKey} />
      </div>
    </div>
  );
}
