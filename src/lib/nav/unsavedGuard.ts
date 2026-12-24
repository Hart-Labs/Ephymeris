import { useCallback, useEffect, useSyncExternalStore } from "react";

/**
 * "This screen has unsaved work": registered by an editor, read by the sidebar. Keyed, so a stale
 * registration can't outlive its editor.
 *
 * Not `useBlocker`: it needs a *data* router and throws under `<HashRouter>`.
 *
 * It covers **sidebar clicks** only, not Back, an in-app `navigate()` or closing the window.
 */

const dirty = new Set<string>();
const subscribers = new Set<() => void>();

function notify(): void {
  for (const cb of subscribers) cb();
}

/** Mark (or clear) a screen as holding unsaved work. */
export function setUnsaved(id: string, isDirty: boolean): void {
  const had = dirty.has(id);
  if (isDirty === had) return;
  if (isDirty) dirty.add(id);
  else dirty.delete(id);
  notify();
}

export function hasUnsaved(): boolean {
  return dirty.size > 0;
}

function subscribe(cb: () => void): () => void {
  subscribers.add(cb);
  return () => {
    subscribers.delete(cb);
  };
}

/** Whether anything on screen is holding unsaved work. */
export function useUnsaved(): boolean {
  return useSyncExternalStore(subscribe, hasUnsaved, () => false);
}

/**
 * Register this screen's dirty state for as long as it is mounted, clearing it
 * on unmount so a discarded editor can't leave the app permanently guarded.
 */
export function useRegisterUnsaved(id: string, isDirty: boolean): void {
  useEffect(() => {
    setUnsaved(id, isDirty);
  }, [id, isDirty]);

  const clear = useCallback(() => setUnsaved(id, false), [id]);
  useEffect(() => clear, [clear]);
}
