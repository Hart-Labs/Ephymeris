import { useEffect } from "react";

/**
 * A view registers how it starts leaving; the sidebar runs it. Clearing the focus **in the same
 * commit as the navigation** starts the constellation's fly-out while the page is still on screen.
 *
 * **Last writer wins, and the unregister is guarded on still holding the slot**: transitions
 * overlap mounts, so an outgoing cleanup often runs *after* the incoming view registered.
 *
 * Synchronous and fire-and-forget. To *stop* a navigation use `unsavedGuard`.
 */

let departure: (() => void) | null = null;

/** Register `fn` as the current screen's departure, returning its unregister. */
export function setDeparture(fn: () => void): () => void {
  departure = fn;
  return () => {
    // Only if we still hold the slot — a view that took over from us owns it.
    if (departure === fn) departure = null;
  };
}

/** Run the current screen's departure, if it registered one. */
export function runDeparture(): void {
  departure?.();
}

/**
 * Register a departure for as long as this component is mounted.
 *
 * `fn` is read through the effect's dependency, so pass a stable callback (a
 * `useCallback`, or a bare setter) rather than an inline closure over changing
 * state — otherwise every render re-registers, which is harmless but pointless.
 */
export function useDeparture(fn: () => void): void {
  useEffect(() => setDeparture(fn), [fn]);
}
