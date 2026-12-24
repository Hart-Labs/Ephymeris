import { useMemo } from "react";

import { KINDS, KIND_COLOR, kindColor, type RigDocument } from "./types";

/**
 * What the wiring is made of: one segment per channel kind, as wide as its share, in the colour
 * that kind wears on the board map. The legend is in `KINDS` order.
 */
export function KindStrip({ doc, className = "" }: { doc: RigDocument; className?: string }) {
  const counts = useMemo(() => {
    const out = new Map<string, number>();
    for (const channel of Object.values(doc.channels ?? {})) {
      out.set(channel.kind, (out.get(channel.kind) ?? 0) + 1);
    }
    // Declared kinds first, in rail order; anything a future document
    // invents trails behind so it still shows rather than being dropped.
    const known = KINDS.filter((k) => out.has(k)).map((k) => [k, out.get(k)!] as const);
    const extra = [...out.entries()].filter(([k]) => !(KINDS as readonly string[]).includes(k));
    return [...known, ...extra];
  }, [doc]);

  const total = counts.reduce((n, [, c]) => n + c, 0);
  if (total === 0) {
    return (
      <span className={`block font-mono text-[10px] text-static/70 ${className}`}>
        no channels declared
      </span>
    );
  }

  return (
    <span className={`block ${className}`}>
      <span className="flex h-1.5 w-full gap-px overflow-hidden rounded-sm" aria-hidden>
        {counts.map(([kind, count]) => (
          <span
            key={kind}
            className="h-full"
            style={{ flex: count, background: kindColor(kind) }}
          />
        ))}
      </span>
      <span className="mt-1 flex flex-wrap gap-x-2.5 gap-y-0.5 font-mono text-[10px]">
        {counts.map(([kind, count]) => (
          <span key={kind} className="flex items-center gap-1 text-static/80">
            <span
              className="size-1.5 rounded-full"
              style={{ background: KIND_COLOR[kind] ?? "var(--color-static)" }}
              aria-hidden
            />
            <span className="text-starlight">{count}</span> {kind}
          </span>
        ))}
      </span>
    </span>
  );
}
