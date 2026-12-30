import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight,
  Check,
  CircleAlert,
  HardDrive,
  ListChecks,
  PlugZap,
  Radio,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router";

import { HudTile } from "@/components/common/HudTile";
import { Button, NumberInput, Segmented } from "@/components/common/controls";
import { Dropdown } from "@/components/common/Dropdown";
import { SkyBackdrop } from "@/features/sky/SkyBackdrop";
import { ElectrodeTile } from "./ElectrodeTile";
import { ProbeMapView } from "./ProbeMapView";
import { RecordingCheckTile, type ThresholdResult } from "./RecordingCheckTile";
import { SavingRows, ThresholdRows } from "./RecordingConfigRows";
import { SessionJourney } from "@/features/sessions/SessionJourney";
import { SettingRow } from "@/features/settings/SettingRow";
import { errorMessage } from "@/features/cohorts/commands";
import { useIntanStatus } from "./context";
import { summarizeRecordingConfig, type RecordingConfigDefaults } from "./defaults";
import {
  applyParsedProbeMap,
  assignPorts,
  configurePayload,
  failedProbeMapParse,
  presentPorts,
  followImplantMaps,
  implantProbeMaps,
  probeMapWaiting,
  reconcileRows,
  recordingReadiness,
  rememberedDefaults,
  saveDirectory,
  type BoxRow,
  type ProbeMapParse,
} from "./recordingSetup";
import {
  siteMarks,
  summarizeImpedance,
  type ImpedanceComparison,
  type ImpedanceSummary,
} from "./impedance";
import { channelRange } from "./probeMath";
import { lowThresholds, raisedThresholds } from "./thresholdCheck";
import { summarizeYield, type RunYield } from "./yield";
import { FILE_FORMATS, type ProbeMap } from "./types";
import { CASCADE, RISE, springPanel } from "@/lib/motion";
import { stepUrl } from "@/features/sessions/flow";
import { getSetupDraft, setSetupDraft } from "@/features/sessions/setupResume";
import { useSessionFlow } from "@/features/sessions/useSessionFlow";
import { useSettings } from "@/features/settings/context";
import { useRecordingDefaults } from "@/features/settings/useRecordingDefaults";
import { useSidecar } from "@/lib/ws/context";
import { CMD, type ChannelThreshold } from "@/lib/ws/protocol";

/**
 * The recording step, between Boxes and Run. After the mapping, because it asks which headstage
 * port each MAPPED box is on. Once per round, prefilled; what is confirmed becomes the new
 * defaults.
 *
 * Nothing here changes RHX until Continue: `intan.configure` applies it in one pass, and every
 * refusal lands in the error strip. Then the thresholds are checked against the noise; a warning
 * holds the step open once, and the same button goes on regardless.
 */

interface RecordingDraft {
  config: RecordingConfigDefaults | null;
  saveRoot: string | null;
  editing: boolean;
  rows: BoxRow[];
}

export function SessionRecording() {
  const { id: sessionId } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { client, status: link } = useSidecar();
  const { settings } = useSettings();
  const { defaults, save } = useRecordingDefaults();
  const intan = useIntanStatus();

  // The form as it was left for another tab (`setupResume.ts`). Seeding below
  // keeps a restored draft's row for every box still mapped, so it wins over
  // the defaults, and follows the mapping for the rest (`reconcileRows`).
  const draftKey = `record:${sessionId ?? ""}`;
  const [draft] = useState(() => getSetupDraft<RecordingDraft>(draftKey));

  // The mapped boxes and the session's own folder come from the sidecar.
  const { session, cohort, boxes, flow, error: loadError } = useSessionFlow(sessionId);
  // Null until the cohort is loaded: no row's probe map is touched before then.
  const implantMaps = useMemo(() => (cohort ? implantProbeMaps(cohort.animals) : null), [cohort]);
  const [config, setConfig] = useState<RecordingConfigDefaults | null>(draft?.config ?? null);
  const [saveRoot, setSaveRoot] = useState<string | null>(
    draft ? draft.saveRoot : defaults.saveRoot,
  );
  const [editing, setEditing] = useState(draft?.editing ?? false);
  const [rows, setRows] = useState<BoxRow[]>(draft?.rows ?? []);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // The threshold check of the setup RHX holds; an edit makes it stale.
  const [checked, setChecked] = useState<ThresholdResult | null>(null);
  // Each recorded animal's latest impedances and the ones before, keyed by animal id.
  const [impedance, setImpedance] = useState<Record<string, ImpedanceComparison>>({});
  const [measuring, setMeasuring] = useState(false);
  // Each recorded animal's recent runs with their spike counts, keyed by animal id.
  const [yieldRuns, setYieldRuns] = useState<Record<string, RunYield[]>>({});

  useEffect(() => {
    if (config === null && rows.length === 0) return;
    setSetupDraft<RecordingDraft>(draftKey, { config, saveRoot, editing, rows });
  }, [draftKey, config, saveRoot, editing, rows]);

  const sessionFolder = session?.folderPath ?? null;
  const saveDir = saveDirectory(sessionFolder, saveRoot);
  const portsPresent = useMemo(() => presentPorts(intan.ports), [intan.ports]);

  // Seed the form once the rig's boxes are in, and follow them when a return
  // to Boxes changed the mapping. Never re-seeded on an `intan.status` tick,
  // and a box still mapped keeps what was typed for it. A box seeded here gets
  // its port guess at once, from the ports RHX reports now.
  useEffect(() => {
    if (boxes.length === 0) return;
    setConfig((current) => current ?? { ...defaults.config });
    setRows((current) => assignPorts(reconcileRows(boxes, defaults, current, implantMaps ?? {}), intan.ports));
    // The defaults are read once, as a starting point.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [boxes]);

  // Each row's probe map is its animal's implant's, the one place it is
  // entered: followed once the cohort is in, and again
  // if the roster changes.
  useEffect(() => {
    if (implantMaps === null) return;
    setRows((current) => followImplantMaps(current, implantMaps));
  }, [implantMaps]);

  // Whenever RHX reports its ports, give each unassigned box the next free
  // one with its whole range (`assignPorts`).
  useEffect(() => {
    setRows((current) => assignPorts(current, intan.ports));
  }, [intan.ports]);

  // Parse every probe map a row has but hasn't parsed: a remembered one on
  // arrival, one reconciling brought (a swap does without changing which boxes
  // there are), and one just chosen. Keyed on which rows are waiting, so
  // choosing the same file again, after a failure or to refresh it, parses again.
  // A parse the link cut off left its row waiting, so it parses again here on
  // reconnect (`failedProbeMapParse`).
  const waiting = rows
    .filter(probeMapWaiting)
    .map((r) => `${r.box}:${r.probeMapPath}`)
    .join("\u0000");
  useEffect(() => {
    if (link !== "connected") return;
    for (const row of rows) {
      if (probeMapWaiting(row) && row.probeMapPath) void loadProbeMap(row.box, row.probeMapPath);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [link, waiting]);

  // What each animal last measured, shown before anything is measured here.
  const animalKey = rows.map((r) => r.animalId).join("\u0000");
  useEffect(() => {
    if (link !== "connected" || rows.length === 0) return;
    let cancelled = false;
    void client
      .call(CMD.INTAN_IMPEDANCE_HISTORY, { animalIds: rows.map((r) => r.animalId) })
      .then((reply) => !cancelled && setImpedance((current) => ({ ...reply.latest, ...current })))
      .catch(() => undefined); // a convenience: the button still measures
    void client
      .call(CMD.INTAN_YIELD_HISTORY, { animalIds: rows.map((r) => r.animalId) })
      .then((reply) => !cancelled && setYieldRuns(reply.history))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [link, animalKey]);

  function patchRow(box: number, changes: Partial<BoxRow>) {
    setChecked(null);
    setRows((current) => current.map((r) => (r.box === box ? { ...r, ...changes } : r)));
  }

  function patchConfig(changes: Partial<RecordingConfigDefaults>) {
    setChecked(null);
    setConfig((current) => (current ? { ...current, ...changes } : current));
  }

  // A reply is applied only to the row that still has that box and path
  // (`applyParsedProbeMap`); one parse per box and path at a time.
  const parsing = useRef(new Set<string>());
  async function loadProbeMap(box: number, path: string) {
    const key = `${box}:${path}`;
    if (parsing.current.has(key)) return;
    parsing.current.add(key);
    let parsed: ProbeMapParse;
    try {
      const reply = await client.call(CMD.INTAN_PARSE_PROBE_MAP, { path });
      parsed = { probeMap: reply.probeMap as ProbeMap };
    } catch (err) {
      parsed = failedProbeMapParse(err, client.getStatus());
    } finally {
      parsing.current.delete(key);
    }
    setRows((current) => applyParsedProbeMap(current, box, path, parsed));
  }

  const recorded = rows.filter((r) => r.record);
  const { checks, overlap, savesSomething, unsortable, firstProblem, ready, hint } = recordingReadiness(
    rows,
    config,
    intan,
    settings.boxes,
    saveDir,
  );
  const okCount = checks.filter((c) => c.ok).length;

  async function applyAndContinue() {
    if (!config || !sessionId) return;
    setBusy(true);
    setError(null);
    try {
      await client.call(CMD.INTAN_CONFIGURE, {
        sessionId,
        config: configurePayload(rows, config, saveRoot, sessionFolder),
      });
      // Remembered as the next recording's starting point.
      void save(rememberedDefaults(rows, config, saveRoot));
      if (config.saveSpikes) {
        const result = await checkThresholds();
        if ("error" in result || lowThresholds(result.channels, defaults.noiseMultiple).length > 0) {
          setChecked(result);
          return;
        }
      }
      navigate(stepUrl.control(sessionId));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** A check that fails is a warning, never a reason not to record. */
  async function checkThresholds(): Promise<ThresholdResult> {
    try {
      return await client.call(CMD.INTAN_CHECK_THRESHOLDS, {});
    } catch (err) {
      return { error: errorMessage(err) };
    }
  }

  async function raiseThresholds(low: ChannelThreshold[]) {
    setBusy(true);
    setError(null);
    try {
      const thresholds = raisedThresholds(low, defaults.noiseMultiple);
      await client.call(CMD.INTAN_SET_THRESHOLDS, { thresholds });
      setChecked((current) =>
        current && "channels" in current
          ? {
              channels: current.channels.map((c) => ({
                ...c,
                thresholdUv: thresholds[c.channel] ?? c.thresholdUv,
              })),
            }
          : current,
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  // Judged against the bounds in the recording defaults, for the channels each
  // box records as the form stands now.
  const summaries = useMemo(() => {
    const out: Record<number, ImpedanceSummary | null> = {};
    for (const row of rows) {
      const comparison = impedance[row.animalId];
      out[row.box] = comparison
        ? summarizeImpedance(
            comparison,
            channelRange(row.port, row.firstChannel, row.lastChannel),
            defaults.impedanceFlags,
          )
        : null;
    }
    return out;
  }, [rows, impedance, defaults.impedanceFlags]);

  const measurable = recorded.filter((r) => r.port !== "");
  const measureBlocked = !intan.connected
    ? "Connect to RHX first."
    : intan.state === "recording" || intan.state === "stopping"
      ? "RHX is recording."
      : measurable.length === 0
        ? "Choose a headstage port for a recording box first."
        : !saveDir
          ? "No save location yet."
          : null;

  async function measureImpedances() {
    if (!sessionId || measureBlocked) return;
    setMeasuring(true);
    setError(null);
    try {
      const reply = await client.call(CMD.INTAN_MEASURE_IMPEDANCE, {
        sessionId,
        saveDirectory: saveDir,
        boxes: measurable.map((r) => ({
          box: r.box,
          port: r.port,
          firstChannel: r.firstChannel,
          lastChannel: r.lastChannel,
        })),
      });
      setImpedance((current) => ({ ...current, ...reply.measurements }));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setMeasuring(false);
    }
  }

  async function connect() {
    setError(null);
    try {
      await client.call(CMD.INTAN_CONNECT, {});
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  const portOptions = portsPresent.map((p) => ({
    value: p,
    label: `Port ${p}`,
    detail: `${intan.ports[p] ?? 0} ch`,
  }));
  // RHX still holds the checked setup: a lost link or a restart undoes that.
  const holding = intan.state === "configured" ? checked : null;
  const warned =
    holding !== null &&
    ("error" in holding || lowThresholds(holding.channels, defaults.noiseMultiple).length > 0);
  const formatLabel = config ? (FILE_FORMATS.find((f) => f.value === config.fileFormat)?.label ?? "") : "";

  return (
    <div className="relative h-full">
      <SkyBackdrop />
      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        // Owns its own exit (`AppShell`): nothing else will fade this route.
        exit={{ opacity: 0 }}
        transition={springPanel}
        className="scrollbar-none pointer-events-none absolute inset-0 overflow-y-auto"
      >
        <section className="pointer-events-auto mx-auto max-w-4xl px-8 py-8">
          <SessionJourney step="record" hint={hint} round={flow.round} recording />
          <h1 className="font-display text-[22px] text-starlight">Set Up the Recording</h1>

          {(error ?? loadError) && (
            <div
              className="mt-4 flex items-start gap-2 rounded-sm border border-halo px-3 py-2 text-[12px]"
              style={{ color: "var(--color-status-error)" }}
            >
              <CircleAlert size={14} strokeWidth={1.75} className="mt-px shrink-0" />
              {error ?? loadError}
            </div>
          )}

          <motion.div variants={CASCADE} initial="hidden" animate="shown" className="mt-6 flex flex-col gap-5">
            <motion.div variants={RISE}>
              <HudTile
                icon={ListChecks}
                label="Readiness"
                status={
                  <span style={okCount === checks.length ? { color: "var(--color-ion)" } : undefined}>
                    {okCount}/{checks.length} ready
                  </span>
                }
              >
                <ul className="px-4 py-2.5">
                  {checks.map((check, index) => (
                    <li key={check.label} className="flex items-center gap-2.5 py-1.5 text-[12px]">
                      <span
                        className="flex size-4 shrink-0 items-center justify-center"
                        style={{ color: check.ok ? "var(--color-ion)" : "var(--color-status-warning)" }}
                      >
                        {check.ok ? (
                          <Check size={13} strokeWidth={2} />
                        ) : (
                          <CircleAlert size={13} strokeWidth={2} />
                        )}
                      </span>
                      <span className={check.ok ? "text-static" : "text-starlight"}>{check.label}</span>
                      {/* The first line is the link itself: its repair is a
                          click here, not a trip to another tab. */}
                      {!check.ok && index === 0 && (
                        <Button variant="outline" className="ml-auto" onClick={() => void connect()}>
                          <PlugZap size={13} strokeWidth={1.75} />
                          Connect
                        </Button>
                      )}
                      {!check.ok && check.fix && (
                        <Button
                          variant="ghost"
                          className={index === 0 ? "" : "ml-auto"}
                          onClick={() => navigate(check.fix!.to)}
                        >
                          {check.fix.label}
                        </Button>
                      )}
                    </li>
                  ))}
                </ul>
              </HudTile>
            </motion.div>

            {config && (
              <motion.div variants={RISE}>
                <HudTile icon={HardDrive} label="Saving" status={formatLabel}>
                  {/* The one per-session fact, always visible. */}
                  <div className="border-b border-halo px-4 py-3">
                    <div className="text-[13px] font-medium text-starlight">Save location</div>
                    <div className="mt-1 font-mono text-[11px] break-all text-static" data-selectable>
                      {saveDir || "—"}
                    </div>
                    {/\s/.test(saveDir) && (
                      <p className="mt-1 text-[11px] leading-relaxed" style={{ color: "var(--color-status-warning)" }}>
                        This path contains a space. If RHX does not keep it exactly as given, Ephymeris
                        refuses to start rather than let RHX record somewhere else.
                      </p>
                    )}
                  </div>

                  <SettingRow
                    label="Using your defaults"
                    description={summarizeRecordingConfig(config)}
                  >
                    <Button variant="ghost" onClick={() => setEditing((e) => !e)}>
                      {editing ? "Done" : "Edit for this session"}
                    </Button>
                  </SettingRow>

                  <AnimatePresence initial={false}>
                    {(editing || !savesSomething || unsortable) && (
                      <motion.div
                        key="edit"
                        initial={{ opacity: 0, height: 0 }}
                        animate={{ opacity: 1, height: "auto" }}
                        exit={{ opacity: 0, height: 0 }}
                        transition={springPanel}
                        className="overflow-hidden"
                      >
                        <SavingRows
                          value={config}
                          onChange={patchConfig}
                          saveRoot={saveRoot}
                          onSaveRoot={(root) => {
                            setChecked(null);
                            setSaveRoot(root);
                          }}
                        />
                        <div className="border-b border-halo px-4 py-2 text-[11px] font-medium text-static">
                          Spike thresholds
                        </div>
                        <ThresholdRows value={config} onChange={patchConfig} />
                        <p className="border-t border-halo px-4 py-2.5 text-[11px] leading-relaxed text-static">
                          Edits here become the new defaults when you continue.
                        </p>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </HudTile>
              </motion.div>
            )}

            <motion.div variants={RISE}>
              <HudTile
                icon={Radio}
                label="Boxes"
                status={
                  rows.length === 0
                    ? "waiting for the mapping"
                    : `${recorded.length} of ${rows.length} recording`
                }
              >
                {rows.length === 0 && (
                  <p className="px-4 py-6 text-center text-[12px] text-static">Waiting for this round's mapping…</p>
                )}
                <div className={rows.length > 0 ? "flex flex-col gap-2.5 p-3" : ""}>
                  {rows.map((row) => {
                    const count = intan.ports[row.port] ?? 0;
                    const din = settings.boxes.find((b) => b.box === row.box)?.intanDigitalIn ?? null;
                    return (
                      <div
                        key={row.box}
                        className={`surface-inset rounded-sm px-3.5 py-3 transition-opacity ${
                          row.record ? "" : "opacity-60"
                        }`}
                      >
                        <div className="flex items-center gap-2.5">
                          <span className="font-mono text-[12px] text-static">Box {row.box}</span>
                          <span className="truncate text-[13px] font-medium text-starlight">{row.animalName}</span>
                          {row.record && (
                            <span
                              className="shrink-0 rounded-sm border border-halo px-1.5 py-0.5 font-mono text-[10px]"
                              style={{ color: din ? "var(--color-static)" : "var(--color-status-warning)" }}
                              title={
                                din
                                  ? "The recording controller's digital input this box's sync line is on"
                                  : "No digital input is bound to this box"
                              }
                            >
                              {din ? `DIN ${din}` : "no DIN"}
                            </span>
                          )}
                          {row.record && !din && (
                            <Button variant="ghost" onClick={() => navigate("/recording")}>
                              Bind one
                            </Button>
                          )}
                          <span className="ml-auto">
                            <Segmented
                              label={`Box ${row.box}: record, or behavior only`}
                              value={row.record ? "record" : "behavior"}
                              options={[
                                { value: "record", label: "Record" },
                                { value: "behavior", label: "Behavior only" },
                              ]}
                              onChange={(v) => patchRow(row.box, { record: v === "record" })}
                            />
                          </span>
                        </div>

                        {row.record && (
                          <div className="mt-3 grid grid-cols-[1fr_200px] gap-4">
                            <div className="flex flex-col gap-2.5">
                              <div className="flex items-center gap-2">
                                <Dropdown
                                  label={`Headstage port for box ${row.box}`}
                                  size="regular"
                                  value={row.port}
                                  options={portOptions}
                                  placeholder={intan.connected && portsPresent.length === 0 ? "no headstage" : "— port —"}
                                  className="w-40"
                                  onChange={(port) =>
                                    patchRow(row.box, {
                                      port,
                                      firstChannel: 0,
                                      lastChannel: Math.max(0, (intan.ports[port] ?? 1) - 1),
                                    })
                                  }
                                />
                                <span className="text-[11px] text-static">channels</span>
                                <NumberInput
                                  label="First channel"
                                  value={row.firstChannel}
                                  fallback={0}
                                  integer
                                  min={0}
                                  max={Math.max(0, row.lastChannel)}
                                  className="w-16"
                                  onChange={(v) => patchRow(row.box, { firstChannel: Number(v) })}
                                />
                                <span className="text-[11px] text-static">to</span>
                                <NumberInput
                                  label="Last channel"
                                  value={row.lastChannel}
                                  fallback={Math.max(0, count - 1)}
                                  integer
                                  min={row.firstChannel}
                                  max={Math.max(0, count - 1)}
                                  className="w-16"
                                  onChange={(v) => patchRow(row.box, { lastChannel: Number(v) })}
                                />
                              </div>
                              <p className="text-[11px] leading-relaxed text-static">
                                {row.probeMapPath
                                  ? `Probe map from ${row.animalName}'s implant.`
                                  : `No probe map. Add one to ${row.animalName}'s implant in the cohort editor.`}
                              </p>
                              {row.probeError && (
                                <p className="text-[11px]" style={{ color: "var(--color-status-error)" }}>
                                  {row.probeError}
                                </p>
                              )}
                            </div>
                            <div className="flex flex-col gap-1">
                              <div className="h-[180px] overflow-hidden rounded-sm border border-halo bg-void/40">
                                {row.probeMap ? (
                                  <ProbeMapView
                                    map={row.probeMap}
                                    channels={channelRange(row.port, row.firstChannel, row.lastChannel)}
                                    marks={summaries[row.box] ? siteMarks(summaries[row.box]!) : undefined}
                                    className="h-full"
                                  />
                                ) : (
                                  <div className="flex h-full items-center justify-center px-4 text-center text-[11px] leading-relaxed text-static">
                                    {!probeMapWaiting(row)
                                      ? "With a probe map on the animal's implant, Mission Control lights this box's sites on it as they fire."
                                      : link === "connected"
                                        ? "Parsing the probe map…"
                                        : "Parses the probe map once the sidecar reconnects."}
                                  </div>
                                )}
                              </div>
                              {row.probeMap && row.probeMapPath && (
                                <div className="truncate font-mono text-[10px] text-static" title={row.probeMapPath}>
                                  {row.probeMapPath.split(/[\\/]/).pop()} · {row.probeMap.siteCount} sites
                                  {row.probeMap.pages.length > 1 ? ` · ${row.probeMap.pages.length} pages` : ""}
                                </div>
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
                {overlap && (
                  <p className="border-t border-halo px-4 py-2.5 text-[12px]" style={{ color: "var(--color-status-error)" }}>
                    {overlap}.
                  </p>
                )}
              </HudTile>
            </motion.div>

            {recorded.length > 0 && (
              <motion.div variants={RISE}>
                <ElectrodeTile
                  rows={recorded.map((r) => ({
                    box: r.box,
                    animalName: r.animalName,
                    summary: summaries[r.box] ?? null,
                    yields: summarizeYield(yieldRuns[r.animalId] ?? [], defaults.activeSiteHz),
                  }))}
                  measuring={measuring}
                  disabledReason={measureBlocked}
                  onMeasure={() => void measureImpedances()}
                />
              </motion.div>
            )}

            {config && (
              <motion.div variants={RISE}>
                <RecordingCheckTile
                  config={config}
                  multiple={defaults.noiseMultiple}
                  result={holding}
                  working={busy}
                  onPatch={patchConfig}
                  onRaise={(low) => void raiseThresholds(low)}
                />
              </motion.div>
            )}

            <motion.div variants={RISE} className="mt-1 flex items-center gap-2">
              <Button
                variant="primary"
                onClick={() => (holding ? navigate(stepUrl.control(sessionId!)) : void applyAndContinue())}
                disabled={!ready || busy}
                {...(!ready && firstProblem ? { title: firstProblem } : {})}
              >
                {busy
                  ? "Configuring RHX…"
                  : warned
                    ? "Continue anyway"
                    : holding
                      ? "Continue to Mission Control"
                      : "Configure RHX and continue"}
                <ArrowRight size={13} strokeWidth={2} />
              </Button>
              <Button
                variant="ghost"
                onClick={() => navigate(stepUrl.boxes(sessionId!))}
              >
                Back to boxes
              </Button>
            </motion.div>
          </motion.div>
        </section>
      </motion.div>
    </div>
  );
}
