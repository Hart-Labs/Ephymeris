import { createContext, useContext } from "react";

import { useStoreValue } from "@/lib/keyedStore";
import type { Tally } from "./boxProgress";
import type { SessionStore } from "./store";
import type {
  ActiveSessions,
  AnimalEnded,
  Prefix,
  RunnerSession,
  TelemetryMetric,
} from "./types";

export const SessionContext = createContext<SessionStore | null>(null);

export function useSessionStore(): SessionStore {
  const store = useContext(SessionContext);
  if (!store) throw new Error("session hooks must be used inside <SessionsProvider>");
  return store;
}

export function usePrefixes(): Prefix[] {
  return useStoreValue(useSessionStore(), "prefixes", (store) => store.getPrefixes());
}

/** The global "what is running?" answer — null until the first load. */
export function useActiveSessions(): ActiveSessions | null {
  return useStoreValue(useSessionStore(), "active", (store) => store.getActive());
}

/** Distinguishes "nothing is running" from "haven't heard back yet". */
export function useActiveLoaded(): boolean {
  return useStoreValue(useSessionStore(), "active", (store) => store.activeIsLoaded());
}

/** The runner-held session, or null — what the sidebar dot and hero CTA read. */
export function useRunningSession(): RunnerSession | null {
  return useStoreValue(useSessionStore(), "active", (store) => store.getActive()?.running ?? null);
}

/** One box's latest rolling live metrics (`session.telemetry`). */
export function useBoxTelemetry(box: number): TelemetryMetric[] {
  return useStoreValue(useSessionStore(), `telemetry:${box}`, (store) => store.getTelemetry(box));
}

/** A task started by hand from Debug Mode is still running on this box. */
export function useDebugRunning(box: number): boolean {
  return useStoreValue(useSessionStore(), `debug:${box}`, (store) => store.isDebugRunning(box));
}

/** One metric's recent values for a box — what the live charts draw. */
export function useMetricHistory(box: number, metricId: string): number[] {
  return useStoreValue(useSessionStore(), `telemetry:${box}`, (store) => store.getHistory(box, metricId));
}

/** One box's run in counts, oldest first (`boxProgress.ts`). */
export function useBoxProgress(box: number): readonly Tally[] {
  return useStoreValue(useSessionStore(), `progress:${box}`, (store) => store.getProgress(box));
}

/** The finished run for one box, once `session.animalEnded` arrives. */
export function useBoxEnded(box: number): AnimalEnded | null {
  return useStoreValue(useSessionStore(), `ended:${box}`, (store) => store.getEnded(box));
}

/** The latest session-file write failure for one box, or null. */
export function useBoxWriteError(box: number): string | null {
  return useStoreValue(useSessionStore(), `writeError:${box}`, (store) => store.getWriteError(box));
}
