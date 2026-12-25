import { AnimatePresence, motion } from "framer-motion";
import { ChevronRight } from "lucide-react";
import { useState } from "react";

import { Dropdown } from "@/components/common/Dropdown";
import { ConfigFields } from "./ConfigFields";
import { springSnappy } from "@/lib/motion";
import {
  defaultConfig,
  editedOverrides,
  withoutOverrides,
  type TaskProfile,
} from "./types";
import { offeredKeys } from "@/features/tasks/exposure";
import { QUICK_TUNE_GROUPS } from "@/features/tasks/topology";

/**
 * Per-box pre-flight config form, straight from the sketch's Task Profile. A sketch with no profile
 * renders nothing and gets a bare `START`.
 *
 * **It holds the operator's edits, not the values.** What it shows is rebuilt from the defaults
 * with `overrides` on top: a seeded snapshot would send an old value to the board when a default
 * changed mid-setup.
 *
 * **Quick tune** (`QUICK_TUNE_GROUPS`) comes first and *removes* its groups from the long list, so
 * no field shows twice. A profile with an `exposed` list offers only those; the rest still ride the
 * `SET` lines.
 */
export function TaskConfigForm({
  profile,
  rigDefaults,
  overrides,
  onOverridesChange,
  disabled = false,
  pinned = false,
}: {
  profile: TaskProfile | null;
  /** This rig's saved defaults for the sketch — with the profile's, what "overridden" is measured against. */
  rigDefaults: Record<string, unknown>;
  /** Only the values the operator set here, keyed by `metadataKey`. */
  overrides: Record<string, unknown>;
  onOverridesChange: (next: Record<string, unknown>) => void;
  disabled?: boolean;
  /** Always open and uncapped: the host shows one form and scrolls it. */
  pinned?: boolean;
}) {
  const [toggled, setOpen] = useState(false);
  const open = pinned || toggled;
  if (!profile || profile.config.length === 0) return null;

  const baseline = defaultConfig(profile, rigDefaults);
  const config = defaultConfig(profile, rigDefaults, overrides);
  const onChange = (next: Record<string, unknown>) =>
    onOverridesChange(editedOverrides(overrides, config, next));
  const onReset = (keys: string[]) => onOverridesChange(withoutOverrides(overrides, keys));

  const offered = offeredKeys(profile);
  const isOffered = (f: { metadataKey: string }) => offered === null || offered.has(f.metadataKey);
  const offeredFields = profile.config.filter(isOffered);

  const overridden = profile.config.filter(
    (f) => f.metadataKey in config && !Object.is(config[f.metadataKey], baseline[f.metadataKey]),
  ).length;

  // Which quick-tune groups this profile actually declares with a FRONT-ROW
  // field — a group whose every field is advanced (an anti-bias profile's
  // pool weights, which do nothing there) would render as a header over a
  // disclosure. A profile with none renders exactly the old single list.
  const promoted = QUICK_TUNE_GROUPS.filter((group) =>
    offeredFields.some((field) => field.group === group && !field.advanced),
  );
  // The header's second glance: how many of the overrides are quick-tune ones,
  // so "2 overridden" on a collapsed card already says whether it is the usual
  // pair of knobs or something deeper.
  const quickOverridden = profile.config.filter(
    (f) =>
      f.group !== undefined &&
      promoted.includes(f.group) &&
      f.metadataKey in config &&
      !Object.is(config[f.metadataKey], baseline[f.metadataKey]),
  ).length;

  return (
    <div className={pinned ? "flex flex-col gap-1.5" : "mt-2 flex flex-col gap-1.5 border-t border-halo pt-2"}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        disabled={pinned}
        className="flex w-full items-center gap-1.5 text-left"
      >
        {!pinned && (
          <motion.span animate={{ rotate: open ? 90 : 0 }} transition={springSnappy} className="flex">
            <ChevronRight size={11} strokeWidth={1.75} className="text-static" />
          </motion.span>
        )}
        <span className="min-w-0 flex-1 truncate font-mono text-[10px] text-static">
          {profile.taskName}
        </span>
        <span className={`text-[10px] ${overridden > 0 ? "text-pulsar" : "text-static/70"}`}>
          {overridden > 0
            ? `${overridden} overridden${
                quickOverridden > 0 && quickOverridden < overridden
                  ? ` · ${quickOverridden} quick`
                  : quickOverridden === overridden && overridden > 0
                    ? " · quick tune"
                    : ""
              }`
            : offered === null
              ? `${profile.config.length} parameters`
              : offered.size === 0
                ? "all parameters at their defaults"
                : `${offered.size} offered · ${profile.config.length - offered.size} at defaults`}
        </span>
      </button>

      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={springSnappy}
            className="overflow-hidden"
          >
            {/* Capped and scrolled, not grown. Forty fields open inline made the
                tile as tall as its contents, so one box's overrides pushed
                the rest of the list off the screen. (Pinned, there is no list
                to push: the host scrolls.) The height animation is unchanged:
                Framer measures this pane, and the pane is never taller than the
                cap. The hairline edges are what make a list cut mid-field read
                as a scroll region rather than a clipping bug. */}
            <div
              className={
                pinned
                  ? "my-1 border-t border-halo py-2"
                  : "my-1 max-h-[min(46vh,380px)] overflow-y-auto border-y border-halo py-2 pr-1"
              }
            >
              {offered !== null && offered.size === 0 && (
                <p className="px-1 py-2 text-[11px] leading-relaxed text-static">
                  This task exposes no parameters: every value is the task's default and is sent as it
                  is. Expose one in the task editor to tune it per animal here.
                </p>
              )}
              {promoted.length > 0 && (
                <div className="mb-3">
                  {/* A matte left rule, not a glow: promoted is an ordering
                      claim, and the accent stays desaturated per the theme. */}
                  <div className="border-l-2 border-pulsar/50 pl-2.5">
                    <div className="mb-1.5 font-mono text-[9px] tracking-wider text-static/70 uppercase">
                      Quick tune
                      <span className="ml-2 normal-case tracking-normal text-static/50">
                        the values turned per animal, per day
                      </span>
                    </div>
                    <div className="flex flex-col gap-3">
                      {promoted.map((group) => (
                        <section key={group}>
                          <div className="mb-1 border-b border-halo pb-1 font-mono text-[10px] tracking-wider text-static uppercase">
                            {group}
                          </div>
                          <ConfigFields
                            profile={profile}
                            config={config}
                            baseline={baseline}
                            onChange={onChange}
                            onReset={onReset}
                            disabled={disabled}
                            only={group}
                            fieldFilter={isOffered}
                          />
                        </section>
                      ))}
                    </div>
                  </div>
                  <div className="mt-3 mb-1 font-mono text-[9px] tracking-wider text-static/50 uppercase">
                    All parameters
                    <span className="ml-2 normal-case tracking-normal">
                      as the sketch declares them
                    </span>
                  </div>
                </div>
              )}
              <ConfigFields
                profile={profile}
                config={config}
                baseline={baseline}
                onChange={onChange}
                onReset={onReset}
                disabled={disabled}
                exclude={promoted}
                fieldFilter={isOffered}
              />
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/**
 * Sketch picker scoped to one box — the themed `Dropdown`, so the list
 * renders on the app's own glass rather than as an OS-white popup. The name
 * carries the row and the category rides the `detail` slot, which reads
 * better than the old `category / name` prefix repeated down the list.
 */
export function SketchPicker({
  sketches,
  value,
  onChange,
  label,
  disabled = false,
  quiet = false,
  className = "",
}: {
  sketches: Array<{ category: string; name: string; path: string }>;
  value: string | null;
  onChange: (path: string | null) => void;
  label: string;
  disabled?: boolean;
  /** A shortcut, not a requirement: never pulses for attention while unset. */
  quiet?: boolean;
  /** Layout-only — forwarded to the underlying control. */
  className?: string;
}) {
  const options = [
    // The explicit clear row: the utility baseline is turned OFF by picking it,
    // and a picker that can only ever tighten its choice would leave "none" a
    // settings-file edit.
    { value: "", label: "— none —" },
    ...sketches.map((s) => ({ value: s.path, label: s.name, detail: s.category })),
  ];
  return (
    <Dropdown
      label={label}
      size="regular"
      value={value ?? ""}
      options={options}
      placeholder="select a sketch"
      onChange={(v) => onChange(v === "" ? null : v)}
      disabled={disabled}
      // The flow is waiting on exactly this control until a sketch is picked —
      // but not while it's locked, when waiting on it would be a lie.
      attention={value === null && !disabled && !quiet}
      className={className}
    />
  );
}
