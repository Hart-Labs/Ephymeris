/**
 * Judging a recording's settings before it starts: what it saves, and each channel's spike threshold against its
 * noise. Pure. Nothing here blocks a recording.
 *
 * Why it matters: a threshold in the noise fires all the time, RHX ignores a channel for a moment after each spike,
 * and real spikes are lost in the gaps. Saved spikes can't bring them back.
 */

import type { ChannelThreshold } from "@/lib/ws/protocol";

import type { RecordingConfigDefaults } from "./defaults";

export const DEFAULT_NOISE_MULTIPLE = 5;

/** A channel is flagged below this share of the multiple: noise measured twice differs by a few percent. */
const LEEWAY = 0.9;

export function normalizeNoiseMultiple(raw: unknown): number {
  return typeof raw === "number" && Number.isFinite(raw) && raw >= 2 && raw <= 20 ? raw : DEFAULT_NOISE_MULTIPLE;
}

/** How many times its noise a channel's threshold is; null for a flat channel. */
export function noiseRatio({ thresholdUv, noiseUv }: ChannelThreshold): number | null {
  return noiseUv ? Math.abs(thresholdUv) / noiseUv : null;
}

export function lowThresholds(channels: readonly ChannelThreshold[], multiple: number): ChannelThreshold[] {
  return channels.filter((c) => {
    const ratio = noiseRatio(c);
    return ratio !== null && ratio < multiple * LEEWAY;
  });
}

/** Each channel's threshold moved out to `multiple` × its noise, on the side of zero it was on. */
export function raisedThresholds(low: readonly ChannelThreshold[], multiple: number): Record<string, number> {
  return Object.fromEntries(
    low.flatMap((c) =>
      c.noiseUv ? [[c.channel, (c.thresholdUv > 0 ? 1 : -1) * Math.min(5000, Math.ceil(multiple * c.noiseUv))]] : [],
    ),
  );
}

export type SavingCheck = {
  name: "Voltage" | "Spikes";
  ok: boolean;
  text: string;
  /** What the row's button changes in the setup. */
  fix: { label: string; patch: Partial<RecordingConfigDefaults> };
};

export function savingChecks(config: RecordingConfigDefaults): SavingCheck[] {
  const voltage = config.saveWideband || config.saveHighpass;
  return [
    {
      name: "Voltage",
      ok: voltage,
      text: voltage
        ? `Saved (${config.saveWideband ? "wideband" : "highpass"})`
        : "Not saved. Spikes a threshold misses are gone for good.",
      fix: { label: "Save wideband", patch: { saveWideband: true } },
    },
    {
      name: "Spikes",
      ok: config.saveSpikes,
      text: config.saveSpikes ? "Saved" : "Not saved.",
      fix: { label: "Save spikes", patch: { saveSpikes: true, saveSpikeSnapshots: true } },
    },
  ];
}
