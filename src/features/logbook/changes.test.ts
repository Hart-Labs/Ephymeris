import { describe, expect, it } from "vitest";

import { changeFacts, changeParts } from "./changes";
import type { RunChange } from "./types";

function change(over: Partial<RunChange> = {}): RunChange {
  return {
    runId: "r",
    sessionId: "s",
    animalId: "a1",
    box: 1,
    task: "GRGL",
    recovered: false,
    previousRunId: "p",
    previousSessionId: "s0",
    first: false,
    taskChange: null,
    boxChange: null,
    params: [],
    paramsKnown: true,
    falseStart: false,
    falseStartSource: null,
    ...over,
  };
}

describe("changeFacts", () => {
  it("separates the values that moved from the settings only one side has", () => {
    const facts = changeFacts(
      change({
        taskChange: { from: "Shaping", to: "GRGL" },
        boxChange: { from: 2, to: 3 },
        params: [
          { key: "holdMs", from: 200, to: 300 },
          { key: "odor", from: null, to: "A" },
          { key: "lazy", from: true, to: null },
          { key: "sides", from: ["L"], to: ["L", "R"] },
        ],
      }),
    );
    expect(facts.task).toEqual({ from: "Shaping", to: "GRGL", revised: false });
    expect(facts.box).toEqual({ from: "2", to: "3" });
    expect(facts.params).toEqual([
      { key: "holdMs", from: "200", to: "300" },
      { key: "sides", from: '["L"]', to: '["L","R"]' },
    ]);
    expect(facts.counted).toBe("odor new, lazy dropped");
    expect(facts.any).toBe(true);
  });

  it("reads the same name under a new hash as a revised definition", () => {
    const facts = changeFacts(change({ taskChange: { from: "GRGL", to: "GRGL" } }));
    expect(facts.task).toEqual({ from: "GRGL", to: "GRGL", revised: true });
  });

  it("has nothing to show for an unchanged run, and only the task for a first one", () => {
    expect(changeFacts(change()).any).toBe(false);
    expect(changeFacts(change({ first: true }))).toMatchObject({ first: true, any: true, params: [] });
  });

  it("prints as the same words the PDF has always used", () => {
    const parts = changeParts(
      change({
        taskChange: { from: "GRGL", to: "GRGL" },
        boxChange: { from: 2, to: 3 },
        params: [
          { key: "holdMs", from: 200, to: 300 },
          { key: "a", from: null, to: 1 },
          { key: "b", from: null, to: 1 },
          { key: "c", from: null, to: 1 },
          { key: "d", from: null, to: 1 },
        ],
      }),
    );
    expect(parts.map((p) => p.text)).toEqual([
      "GRGL definition revised",
      "box 2 → 3",
      "holdMs 200 → 300",
      "4 settings new",
    ]);
    expect(parts.map((p) => p.mono)).toEqual([false, false, true, false]);
    expect(changeParts(change({ first: true })).map((p) => p.text)).toEqual(["first run · GRGL"]);
  });
});
