import { describe, expect, it } from "vitest";

import { DEFAULT_RECORDING_DEFAULTS, normalizeRecordingDefaults } from "./defaults";
import { lowThresholds, raisedThresholds, savingChecks } from "./thresholdCheck";

const site = (channel: string, thresholdUv: number, noiseUv: number | null) => ({ box: 1, channel, thresholdUv, noiseUv });

describe("lowThresholds", () => {
  it("flags a threshold more than a tenth short of the multiple, of either sign", () => {
    const channels = [
      site("A-000", -40, 10),
      site("A-001", -46, 10),
      site("A-002", 40, 10),
      site("A-003", 60, 10),
    ];
    expect(lowThresholds(channels, 5).map((c) => c.channel)).toEqual(["A-000", "A-002"]);
  });

  it("does not judge a flat channel", () => {
    expect(lowThresholds([site("A-000", -40, null)], 5)).toEqual([]);
  });
});

describe("raisedThresholds", () => {
  it("moves each out to the multiple on its own side of zero, and clears the warning", () => {
    const low = [site("A-000", -40, 10.21), site("A-002", 40, 10)];
    const raised = raisedThresholds(low, 5);
    expect(raised).toEqual({ "A-000": -52, "A-002": 50 });
    expect(lowThresholds(low.map((c) => ({ ...c, thresholdUv: raised[c.channel]! })), 5)).toEqual([]);
  });

  it("stays inside what RHX takes", () => {
    expect(raisedThresholds([site("A-000", -70, 2000)], 5)).toEqual({ "A-000": -5000 });
  });
});

describe("savingChecks", () => {
  const base = DEFAULT_RECORDING_DEFAULTS.config;
  const verdicts = (patch: Partial<typeof base>) => savingChecks({ ...base, ...patch }).map((c) => c.ok);

  it("wants voltage and spikes; highpass counts as voltage", () => {
    expect(verdicts({ saveWideband: false, saveHighpass: true, saveSpikes: true })).toEqual([true, true]);
    expect(verdicts({ saveWideband: false, saveSpikes: true })).toEqual([false, true]);
    expect(verdicts({ saveWideband: true, saveSpikes: false })).toEqual([true, false]);
    expect(verdicts({ saveWideband: false, saveSpikes: false, saveLowpass: true })).toEqual([false, false]);
  });

  it("offers fixes that clear the warnings", () => {
    const bad = { ...base, saveWideband: false, saveSpikes: false, saveSpikeSnapshots: false };
    const fixed = savingChecks(bad).reduce((config, check) => ({ ...config, ...check.fix.patch }), bad);
    expect(savingChecks(fixed).every((c) => c.ok)).toBe(true);
  });
});

it("keeps the multiple in the recording defaults, and heals a bad one", () => {
  expect(normalizeRecordingDefaults({ noiseMultiple: 4.5 }).noiseMultiple).toBe(4.5);
  expect(normalizeRecordingDefaults({ noiseMultiple: 0 }).noiseMultiple).toBe(5);
  expect(normalizeRecordingDefaults(null).noiseMultiple).toBe(5);
});
