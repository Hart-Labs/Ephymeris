import { useMemo } from "react";

import { useLastRuns } from "@/features/analytics/useLastRuns";
import type { Cohort } from "@/features/cohorts/types";
import { useAllPortStatuses } from "@/features/rig/context";
import { Constellation3D } from "./Constellation3D";
import type { SessionBox, TaskProfile } from "./types";
import { useBoxAccuracies } from "./useBoxAccuracies";

/** Trials the star temperatures average over — matches `StarPanel`'s readout
 *  and the task profiles' own live-metric window, so they never disagree. */
const ACCURACY_WINDOW = 20;

/**
 * Mission Control's sky, apart from its chrome so that a strobe re-renders only the stars.
 *
 * Every animal in the cohort gets a star; only those whose box is actually IN_SESSION are lit and
 * interactive. A lit star's temperature is that animal's pooled rolling accuracy, so the overview
 * answers "who is doing well" without opening a panel.
 */
export function SessionSky({
  cohortId,
  cohort,
  boxes,
  profiles,
  focusedId,
  onFocus,
  frameShift,
}: {
  cohortId: string | null;
  cohort: Cohort | null;
  boxes: SessionBox[];
  profiles: Record<string, TaskProfile | null | undefined>;
  focusedId: string | null;
  onFocus: (animalId: string | null) => void;
  frameShift: number;
}) {
  const portStates = useAllPortStatuses();
  const accuracies = useBoxAccuracies(boxes, ACCURACY_WINDOW, profiles);
  const cohortIds = useMemo(() => (cohortId ? [cohortId] : []), [cohortId]);
  const lastRuns = useLastRuns(cohortIds);
  const animals = useMemo(() => {
    const boxOf = new Map(boxes.map((b) => [b.animalId, b.box]));
    return (cohort?.animals ?? []).map((animal) => {
      const box = boxOf.get(animal.id);
      const lastRun = lastRuns.get(animal.id);
      return {
        animalId: animal.id,
        name: animal.name,
        lit: box !== undefined && portStates[box]?.state === "IN_SESSION",
        accuracy: accuracies[animal.id] ?? null,
        box: box ?? null,
        cage: animal.cage,
        lastRunAt: lastRun?.at ?? null,
        lastRunBox: lastRun?.box ?? null,
      };
    });
  }, [cohort, boxes, portStates, accuracies, lastRuns]);

  return (
    <Constellation3D
      cohortId={cohortId ?? ""}
      animals={animals}
      focusedId={focusedId}
      onFocus={onFocus}
      frameShift={frameShift}
    />
  );
}
