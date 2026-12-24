import { Dropdown, type DropdownOption } from "@/components/common/Dropdown";
import type { StrategyProfile } from "./view";

/**
 * Which task profile the strategy plane is showing: every profile **the cohort's data contains**,
 * embedded and inferred ones included. One that cannot make a plane is shown disabled with its
 * reason, never hidden.
 */
export function ProfilePicker({
  profiles,
  value,
  onChange,
  labels,
}: {
  profiles: StrategyProfile[];
  value: string;
  onChange: (hash: string) => void;
  /** Profile hash → program name (`taskLabels`), which now prefers the name a
   *  run RECORDED over the path this machine resolved. */
  labels: Map<string, string>;
}) {
  if (profiles.length <= 1) return null;

  const options: DropdownOption[] = profiles.map(({ group, axes, reason }) => {
    const runs = `${group.runCount} run${group.runCount === 1 ? "" : "s"}`;
    return {
      value: group.hash,
      label: labels.get(group.hash) ?? group.taskName ?? "unknown program",
      // The second name a binding has, the same slot the trial table's pickers
      // use: how much data is behind it, and what it can and cannot draw.
      detail: axes ? `${runs} · ${planeShape(axes)}` : `${runs} · ${reason}`,
      disabled: axes === null,
    };
  });

  return (
    <Dropdown
      value={value}
      options={options}
      placeholder="choose a task…"
      label="Task profile on the strategy plane"
      className="min-w-[13rem]"
      onChange={onChange}
    />
  );
}

function planeShape(axes: NonNullable<StrategyProfile["axes"]>): string {
  const total = axes.x.ids.length + axes.y.ids.length;
  return `${total} condition${total === 1 ? "" : "s"} on 2 axes`;
}
