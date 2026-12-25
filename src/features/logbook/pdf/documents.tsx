/**
 * The session log on paper: one session, or a cohort's whole logbook. Pure layout over
 * `features/logbook/document.ts`'s model: every string is decided there, where it is tested.
 */

import type { ReactNode } from "react";

import type { DocCohort, DocPerformance, DocSession, DocWeek } from "../document";

import { SheetPageView } from "./sheet";

/** Any text as a CSS string. Escaping `<` keeps a name from closing the style element. */
const cssString = (text: string) =>
  `"${text.replace(/["\\<\n]/g, (char) => `\\${char.charCodeAt(0).toString(16)} `)}"`;

function PageRules({ footer }: { footer: string }) {
  const type = 'font: 6.5pt "JetBrains Mono", "Inter", "Inter Latin Ext", "Inter Greek"; color: #5d5871; vertical-align: top; padding-top: 14pt;';
  const css = `@page log {
    size: letter;
    margin: 40pt 44pt 52pt;
    @bottom-left { content: ${cssString(footer)}; white-space: nowrap; ${type} }
    @bottom-right { content: counter(page) " / " counter(pages); ${type} }
  }`;
  return <style dangerouslySetInnerHTML={{ __html: css }} />;
}

function SessionHeader({ session, cohortName }: { session: DocSession; cohortName: string }) {
  return (
    <div className="session-head">
      <div className="kicker">Session log · {cohortName}</div>
      <div className="title">{session.title}</div>
      <div className="subtitle">{session.longDate}</div>
      <div className="status">{session.status}</div>
      <div className="row readouts">
        <Readout label="Date" value={session.date} />
        <Readout label="Start" value={session.start} />
        <Readout label="End" value={session.end} />
        <Readout label="Elapsed" value={session.elapsed} className="elapsed" />
      </div>
      {session.setup && <div className="fine">{session.setup}</div>}
    </div>
  );
}

function Readout({ label, value, className }: { label: string; value: string; className?: string }) {
  return (
    <div className={className}>
      <div className="kicker">{label}</div>
      <div className="value">{value}</div>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="section">
      <div className="section-title">{title}</div>
      {children}
    </div>
  );
}

/** One cell of a table: its own share of the row, or a fixed width in points. */
function Cell({ width, className = "", children }: { width?: number; className?: string; children: ReactNode }) {
  return (
    <div className={width ? `fixed ${className}` : className} style={width ? { width: `${width}pt` } : undefined}>
      {children}
    </div>
  );
}

/**
 * The screen's table on paper (`SessionTable`'s layout): one column per
 * condition, grouped under the well it pays at, each cell the rewarded share
 * over R/A, and the run's clock folded under the animal's name — so ten
 * conditions fit a Letter page's 524pt without shrinking the type.
 */
function Performance({ performance }: { performance: DocPerformance }) {
  const groups = [{ name: "all", code: null }, ...performance.conditions];
  return (
    <div className="performance">
      {performance.wells && (
        <div className="row th">
          <div className="fixed animal" />
          <div />
          {performance.wells.map((well, index) => (
            <div key={index} style={{ flexGrow: well.span, textAlign: "center" }}>
              {well.label}
            </div>
          ))}
        </div>
      )}
      <div className="row head th">
        <div className="fixed animal">animal</div>
        {groups.map((group, index) => (
          <div key={group.name + index} className="right">
            <div style={index === 0 ? { color: "var(--ink)" } : undefined}>{group.name}</div>
            {group.code !== null && <div className="time">{group.code}</div>}
          </div>
        ))}
      </div>
      {performance.rows.map((row) => (
        <div key={row.animal + row.start} className="row line">
          <div className="fixed animal">
            <div className="animal">{row.animal}</div>
            <div className="time">
              {row.start}–{row.end}
            </div>
          </div>
          {row.note ? (
            <div className="td right muted">{row.note}</div>
          ) : (
            row.cells.map((cell, index) => (
              <div key={index} className="right">
                <div className={cell.thin ? "td muted" : "td"}>
                  {cell.rate}
                  {cell.thin ? "*" : ""}
                </div>
                <div className="time">{cell.counts}</div>
              </div>
            ))
          )}
        </div>
      ))}
      <div className="fine">
        Each cell: the share of sampled trials that ended with the reward delivered, over R/A —
        trials rewarded / trials sampled to completion. * fewer trials than the cohort's minimum —
        read loosely.
      </div>
    </div>
  );
}

function SessionBody({ session }: { session: DocSession }) {
  const changes = session.changes.filter((change) => change.parts.length > 0);
  return (
    <>
      {(session.operator || session.summary) && (
        <Section title="Operator and summary">
          {session.operator && (
            <div>
              <span className="meta">Operator </span>
              {session.operator}
            </div>
          )}
          {session.summary && <div style={{ marginTop: "3pt" }}>{session.summary}</div>}
        </Section>
      )}

      <Section title={`Notes (${session.notes.length})`}>
        {session.notes.length === 0 ? (
          <div className="empty">No notes.</div>
        ) : (
          session.notes.map((note, index) => (
            <div key={index} className="row line note">
              <div className="fixed gutter">
                <div className="offset">{note.offset}</div>
                <div className="time">{note.time}</div>
              </div>
              <div>
                <div className="meta">
                  {note.tag} · {note.scope}
                  {note.flag && <span className="flag">{`  ${note.flag}`}</span>}
                </div>
                <div className="body">{note.body}</div>
              </div>
            </div>
          ))
        )}
      </Section>

      <Section title="Performance">
        {session.performance ? (
          <Performance performance={session.performance} />
        ) : (
          <div className="empty">No runs were scored for this session.</div>
        )}
      </Section>

      {session.weights.length > 0 && (
        <Section title="Weights">
          <div className="row head th">
            <Cell width={110}>animal</Cell>
            <Cell width={70} className="right">weight</Cell>
            <Cell width={70} className="right">change</Cell>
            <Cell width={90} className="right">of baseline</Cell>
          </div>
          {session.weights.map((row) => (
            <div key={row.animal} className="row line">
              <Cell width={110}>{row.animal}</Cell>
              <Cell width={70} className="td right">{row.weight}</Cell>
              <Cell width={70} className="td right">{row.change}</Cell>
              <Cell width={90} className="td right">
                {row.share}
                {row.low ? " (low)" : ""}
              </Cell>
            </div>
          ))}
          <div className="fine">
            Change is since the weigh-in before. The share is of the weight marked as the animal's
            baseline; low is under 85% of it.
          </div>
        </Section>
      )}

      {session.recording.length > 0 && (
        <Section title="Recording">
          {session.recording.map((row) => (
            <div key={row.animal} className="row line">
              <Cell width={110}>{row.animal}</Cell>
              <Cell width={130} className="td">{row.sites}</Cell>
              <Cell>{row.verdict}</Cell>
            </div>
          ))}
          <div className="fine">
            Unit-like sites: an estimate of what there is to sort, from spike amplitude over each
            site's noise. Not sorted units.
          </div>
        </Section>
      )}

      <Section title="What changed since each animal's previous run">
        {changes.length === 0 ? (
          <div className="empty">{session.changes.length === 0 ? "No runs recorded." : "Nothing changed."}</div>
        ) : (
          changes.map((change) => (
            <div key={change.animal + change.box} className="row line">
              <Cell width={110}>
                {change.animal} <span className="time">{change.box}</span>
              </Cell>
              <Cell>{change.parts.join(" · ")}</Cell>
            </div>
          ))
        )}
        {session.changesNote && <div className="fine">{session.changesNote}</div>}
      </Section>
    </>
  );
}

function Sessions({ sessions, cohortName }: { sessions: DocSession[]; cohortName: string }) {
  return (
    <div className="log">
      {sessions.map((session) => (
        <div key={session.id} className="session">
          <SessionHeader session={session} cohortName={cohortName} />
          <SessionBody session={session} />
        </div>
      ))}
    </div>
  );
}

/** The week's log sheet first, then the full log of each session that week, oldest first. */
export function WeekLogDocument({
  week,
  cohortName,
  exportedAt,
}: {
  week: DocWeek;
  cohortName: string;
  exportedAt: string;
}) {
  return (
    <>
      <PageRules footer={`Ephymeris · ${cohortName} · week of ${week.span} · exported ${exportedAt}`} />
      {week.sheets.map((sheet) => (
        <SheetPageView key={sheet.key} sheet={sheet} exportedAt={exportedAt} />
      ))}
      <Sessions sessions={week.sessions} cohortName={cohortName} />
    </>
  );
}

/** Every page of the log sheet, then the cover and each session's full log. */
export function CohortLogbookDocument({ cohort }: { cohort: DocCohort }) {
  return (
    <>
      <PageRules footer={`Ephymeris · ${cohort.cohortName} · logbook · exported ${cohort.exportedAt}`} />
      {cohort.sheets.map((sheet) => (
        <SheetPageView key={sheet.key} sheet={sheet} exportedAt={cohort.exportedAt} />
      ))}
      <div className="log cover">
        <div className="kicker">Logbook</div>
        <div className="title">{cohort.cohortName}</div>
        <div className="subtitle">{cohort.span}</div>
        <div className="row readouts">
          <Readout label="Sessions" value={String(cohort.sessions.length)} />
          <Readout label="Notes" value={String(cohort.noteCount)} />
          <Readout label="Open flags" value={String(cohort.openFlags.length)} />
        </div>
        <div className="fine">
          Exported {cohort.exportedAt}. Times are local to the rig. Elapsed time runs from each
          session's first round start to its last round end.
        </div>
        {cohort.openFlags.length > 0 && (
          <div style={{ marginTop: "36pt" }}>
            <div className="section-title">Still open</div>
            {cohort.openFlags.map((flag, index) => (
              <div key={index} className="line note">
                <div className="meta">
                  {flag.tag} · {flag.scope} · from {flag.from}
                </div>
                <div className="body">{flag.body}</div>
              </div>
            ))}
          </div>
        )}
      </div>
      <Sessions sessions={cohort.sessions} cohortName={cohort.cohortName} />
    </>
  );
}
