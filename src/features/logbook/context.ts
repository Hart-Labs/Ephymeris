import { createContext, useContext } from "react";

import { useStoreValue } from "@/lib/keyedStore";
import type { LogbookEntry, LogbookStore } from "./store";

export const LogbookContext = createContext<LogbookStore | null>(null);

export function useLogbookStore(): LogbookStore {
  const store = useContext(LogbookContext);
  if (!store) throw new Error("logbook hooks must be used inside <LogbookProvider>");
  return store;
}

export function useLogbook(cohortId: string | null): LogbookEntry {
  return useStoreValue(useLogbookStore(), "data", (store) => store.getEntry(cohortId));
}

export function useLogCohort(): string | null {
  return useStoreValue(useLogbookStore(), "selection", (store) => store.getCohortId());
}

export function useLogSession(): string | null {
  return useStoreValue(useLogbookStore(), "selection", (store) => store.getSessionId());
}
