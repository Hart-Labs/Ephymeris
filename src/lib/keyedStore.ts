import { useCallback, useSyncExternalStore } from "react";

/** A store with keyed subscriptions, so a change re-renders only what reads that key. */
export class KeyedStore {
  private readonly subscribers = new Map<string, Set<() => void>>();

  subscribe(key: string, callback: () => void): () => void {
    const set = this.subscribers.get(key) ?? new Set();
    this.subscribers.set(key, set.add(callback));
    return () => {
      set.delete(callback);
    };
  }

  protected notify(key: string): void {
    this.subscribers.get(key)?.forEach((callback) => callback());
  }

  /** Every key that starts with one of these prefixes. */
  protected notifyAll(...prefixes: string[]): void {
    for (const key of this.subscribers.keys()) {
      if (prefixes.some((prefix) => key.startsWith(prefix))) this.notify(key);
    }
  }
}

/** Re-renders when `key` is notified and `read` returns something new, so `read` must return a stable value. */
export function useStoreValue<S extends KeyedStore, T>(store: S, key: string, read: (store: S) => T): T {
  const subscribe = useCallback((callback: () => void) => store.subscribe(key, callback), [store, key]);
  return useSyncExternalStore(subscribe, () => read(store));
}
