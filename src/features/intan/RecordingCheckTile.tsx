import { Check, CircleAlert, Minus, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

import { HudTile } from "@/components/common/HudTile";
import { Button } from "@/components/common/controls";
import type { ChannelThreshold } from "@/lib/ws/protocol";
import type { RecordingConfigDefaults } from "./defaults";
import { lowThresholds, noiseRatio, savingChecks } from "./thresholdCheck";

/** What the last threshold check found, or why it could not. */
export type ThresholdResult = { channels: ChannelThreshold[] } | { error: string };

/**
 * The Record step's last look before recording: voltage saved, spikes saved,
 * thresholds clear of the noise. It warns and offers a fix; it never blocks.
 */
export function RecordingCheckTile({
  config,
  multiple,
  result,
  working,
  onPatch,
  onRaise,
}: {
  config: RecordingConfigDefaults;
  multiple: number;
  /** Null until this setup's thresholds have been checked. */
  result: ThresholdResult | null;
  working: boolean;
  onPatch: (patch: Partial<RecordingConfigDefaults>) => void;
  onRaise: (low: ChannelThreshold[]) => void;
}) {
  const saving = savingChecks(config);
  const channels = result && "channels" in result ? result.channels : null;
  const low = channels ? lowThresholds(channels, multiple) : [];
  const warnings = saving.filter((c) => !c.ok).length + (low.length > 0 || (result && "error" in result) ? 1 : 0);
  return (
    <HudTile
      icon={ShieldCheck}
      label="Recording check"
      status={
        warnings > 0 ? (
          <span style={{ color: "var(--color-status-warning)" }}>
            {warnings} {warnings === 1 ? "warning" : "warnings"}
          </span>
        ) : undefined
      }
    >
      <ul className="px-4 py-2">
        {saving.map((check) => (
          <Line key={check.name} name={check.name} state={check.ok ? "ok" : "warning"} text={check.text}>
            {!check.ok && (
              <Button variant="outline" disabled={working} onClick={() => onPatch(check.fix.patch)}>
                {check.fix.label}
              </Button>
            )}
          </Line>
        ))}
        {config.saveSpikes && (
          <Line name="Thresholds" {...thresholdLine(result, low, multiple, working)}>
            {low.length > 0 && (
              <Button variant="outline" disabled={working} onClick={() => onRaise(low)}>
                Set {low.length} to {multiple}×
              </Button>
            )}
          </Line>
        )}
      </ul>
      {low.length > 0 && (
        <div className="border-t border-halo px-4 py-2.5">
          <LowChannels low={low} />
          {config.threshold.mode !== "keep" && (
            <p className="mt-2 text-[11px] leading-relaxed text-static">
              Your setup gives every channel its threshold again next time. To keep the new ones, choose Keep RHX's
              under Spike thresholds then.
            </p>
          )}
        </div>
      )}
    </HudTile>
  );
}

type LineState = "ok" | "warning" | "waiting";

function thresholdLine(
  result: ThresholdResult | null,
  low: readonly ChannelThreshold[],
  multiple: number,
  working: boolean,
): { state: LineState; text: string } {
  if (working) return { state: "waiting", text: "Working with RHX…" };
  if (!result) return { state: "waiting", text: "Checked when you configure RHX: about 4 seconds of listening, nothing recorded." };
  if ("error" in result) return { state: "warning", text: `Not checked. ${result.error}` };
  const flat = result.channels.filter((c) => noiseRatio(c) === null).length;
  const flatNote = flat > 0 ? ` ${flat} flat, not judged.` : "";
  const total = result.channels.length;
  return low.length > 0
    ? { state: "warning", text: `${low.length} of ${total} channels are too close to the noise.${flatNote}` }
    : { state: "ok", text: `About ${multiple}× the noise or more on every channel judged.${flatNote}` };
}

const MARK = {
  ok: { Icon: Check, color: "var(--color-ion)" },
  warning: { Icon: CircleAlert, color: "var(--color-status-warning)" },
  waiting: { Icon: Minus, color: "var(--color-static)" },
};

function Line({
  name,
  state,
  text,
  children,
}: {
  name: string;
  state: LineState;
  text: string;
  children?: ReactNode;
}) {
  const { Icon, color } = MARK[state];
  return (
    <li className="flex min-h-9 items-center gap-2.5 py-1 text-[12px]">
      <Icon size={13} strokeWidth={2} className="shrink-0" style={{ color }} />
      <span className="w-20 shrink-0 text-starlight">{name}</span>
      <span className={`flex-1 ${state === "warning" ? "text-starlight" : "text-static"}`}>{text}</span>
      {children}
    </li>
  );
}

/** "Box 1  A-003 3.1×  A-007 3.4×", the worst first within each box. */
function LowChannels({ low }: { low: readonly ChannelThreshold[] }) {
  const boxes = [...new Set(low.map((c) => c.box))].sort((a, b) => a - b);
  return (
    <div className="flex flex-col gap-1 font-mono text-[10px]">
      {boxes.map((box) => (
        <div key={box} className="flex flex-wrap gap-x-3 gap-y-0.5">
          <span className="text-static">Box {box}</span>
          {low
            .filter((c) => c.box === box)
            .sort((a, b) => noiseRatio(a)! - noiseRatio(b)!)
            .map((c) => (
              <span
                key={c.channel}
                style={{ color: "var(--color-status-warning)" }}
                title={`Threshold ${c.thresholdUv} µV, noise ${c.noiseUv} µV`}
              >
                {c.channel} {noiseRatio(c)!.toFixed(1)}×
              </span>
            ))}
        </div>
      ))}
    </div>
  );
}
