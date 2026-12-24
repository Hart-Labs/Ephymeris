import { useMemo } from "react";

import { LiveStateMachine } from "@/features/tasks/SketchStateMachine";
import { LivePanels } from "./LivePanels";
import { MetricStrip } from "./MetricStrip";
import { PanelFrame, Readout, type PanelProps } from "./StarPanelFrame";
import { usePortStatus } from "@/features/rig/context";
import { useBoxTelemetry } from "./context";
import { rollingAccuracy } from "./liveTrials";
import { useLiveTrials } from "./useLiveTrials";
import { metricLabels, useTaskProfile } from "./useTaskProfiles";
import { taskGraph } from "@/features/tasks/topology";
import { useLiveNode } from "@/features/tasks/useLiveNode";

/**
 * The zoomed-in star view, sized so **everything is on screen at once**: the header, the trial flow
 * with a token on the current state, the live charts, the rolling metrics, and the strobe feed that
 * shows the box is still talking.
 */

/** Trials the star's temperature averages over — the same window the task's
 *  own live metrics use, so the two readouts agree. */
const ACCURACY_WINDOW = 20;

export function StarPanel(props: PanelProps) {
  const { box } = props;
  const profile = useTaskProfile(box.sketchPath);
  const metrics = useBoxTelemetry(box.box);
  const labels = useMemo(() => metricLabels(profile), [profile]);
  const port = usePortStatus(box.box);
  const live = port.state === "IN_SESSION";

  const { state: trials, usable } = useLiveTrials(box.box, profile?.strobes);
  const model = useMemo(() => taskGraph(profile), [profile]);
  const { node: liveNode, condition: liveCondition } = useLiveNode(
    box.box,
    model,
    profile?.strobes,
  );
  /**
   * Conditions this box has actually presented so far, for the tick strip.
   *
   * `trials.odorCodes` accumulates only from trials the session has *seen*, so
   * this is the one readout on the screen that can say a declared condition has
   * not come up yet — the sparklines below enumerate observed odors and cannot.
   * That is the first-ten-minutes question.
   */
  const observedConditions = useMemo(() => {
    const names = new Set(
      trials.odorCodes.map((code) => (profile?.strobes?.[code] ?? "").toUpperCase()),
    );
    return new Set(
      model.conditions.filter((c) => names.has(c.strobeName)).map((c) => c.id),
    );
  }, [trials.odorCodes, profile, model]);
  const accuracy = useMemo(
    () => rollingAccuracy(trials.trials, ACCURACY_WINDOW),
    [trials.trials],
  );

  return (
    <PanelFrame
      {...props}
      profile={profile}
      live={live}
      readout={
        // The star's own temperature, stated in words — the constellation
        // encodes it as colour, and a colour scale nobody can read precisely
        // still needs its number somewhere.
        <Readout
          title="Rolling accuracy"
          value={accuracy}
          count={trials.trials.length}
        />
      }
      flow={
        model.usable && (
          /* The sketch viewer's state machine, live: same glyphs, same
             CSS-pixel type at every panel width, with the box's current
             state wearing the token and the caption strip narrating it. */
          <LiveStateMachine
            model={model}
            liveNode={liveNode}
            liveCondition={liveCondition}
            observedConditions={observedConditions}
          />
        )
      }
      charts={
        usable ? (
          <LivePanels
            live={trials}
            strobeNames={profile?.strobes ?? {}}
            // 32, down from 36 when the trial flow was the smaller drawing:
            // the state machine above earns its extra rows out of the
            // charts' aspect so the panel still fits 1080 without scrolling.
            chartHeight={32}
          />
        ) : (
          <p className="text-[11px] leading-relaxed text-static">
            {profile
              ? "This sketch's Task Profile doesn't declare the strobes the panels are derived from, so only the strobe feed is available."
              : "No Task Profile for this sketch — only the strobe feed is available."}
          </p>
        )
      }
      metrics={
        <MetricStrip box={box.box} metrics={metrics} labels={labels} bare />
      }
    />
  );
}
