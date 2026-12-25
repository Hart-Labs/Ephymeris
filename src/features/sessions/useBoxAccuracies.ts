import { useMemo } from "react";

import { useStoreValue } from "@/lib/keyedStore";
import { useSessionStore } from "./context";
import { recentAccuracy, vocabFrom, vocabIsUsable } from "./liveTrials";
import type { SessionBox, TaskProfile } from "./types";

/**
 * Pooled rolling accuracy per animal, for the constellation's star temperatures.
 * The snapshot is text, so a strobe re-renders the sky only when a figure moves.
 */
export function useBoxAccuracies(
  boxes: SessionBox[],
  window: number,
  /** Sketch path → its profile, from `useTaskProfiles`. */
  profiles: Record<string, TaskProfile | null | undefined>,
): Record<string, number | null> {
  const readers = useMemo(
    () =>
      boxes.map(({ animalId, box, sketchPath }) => ({
        animalId,
        box,
        vocab: vocabFrom(profiles[sketchPath]?.strobes ?? {}),
      })),
    [boxes, profiles],
  );
  const figures = useStoreValue(useSessionStore(), "strobes", (store) =>
    JSON.stringify(
      readers.map(({ animalId, box, vocab }) => [
        animalId,
        vocabIsUsable(vocab) ? recentAccuracy(store.getStrobes(box), vocab, window) : null,
      ]),
    ),
  );
  return useMemo(() => Object.fromEntries(JSON.parse(figures)), [figures]);
}
