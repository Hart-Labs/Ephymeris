/** The logbook as the HTML the shell prints: every page's worth is there, and typed text stays text. */

import { describe, expect, it } from "vitest";

import { cohortHtml, weekHtml } from "./pdf/export";

import { forPrint, SHEET, type DocCohort, type DocSession, type DocWeek, type SheetPage } from "./document";

function session(n: number): DocSession {
  const cell = { counts: "42/60", rate: "70%", thin: false };
  return {
    id: `s${n}`,
    title: `2O-Bdisc_${n}`,
    date: "2026-10-02",
    longDate: "Friday 2 October 2026",
    status: "Completed",
    start: "09:00:00",
    end: "09:56:00",
    elapsed: "56:00",
    setup: "Set-up began 08:50:00",
    operator: "CJ",
    summary: "Steady session... remy3 slow to start -- check the spout.",
    notes: [
      { offset: "T+08:00", time: "09:08:00", tag: "Hardware", scope: "Box 2", body: "Beam flickers => re-seated.", flag: "carry forward" },
    ],
    performance: {
      conditions: [
        { name: "Odor A", code: "101" },
        { name: "Odor B", code: "103" },
      ],
      wells: [
        { label: "Right well →", span: 1 },
        { label: "← Left well", span: 1 },
      ],
      rows: [1, 2, 3, 4, 5, 6].map((i) => ({
        animal: `remy${i}`,
        start: "09:00:00",
        end: "~09:56:00",
        cells: [cell, cell, { ...cell, thin: true }],
        note: null,
      })),
    },
    changes: [{ animal: "remy1", box: "box 1", parts: ["rewardUl 20 → 25"] }],
    changesNote: null,
    weights: [
      { animal: "remy1", weight: "312.4 g", change: "−2.1", share: "92%", low: false },
      { animal: "remy2", weight: "281.0 g", change: "—", share: "baseline", low: false },
    ],
    recording: [{ animal: "remy1", sites: "9 / 16 unit-like", verdict: "Sort first" }],
  };
}

/** An eight-odor sheet, every block full, every count thin — the densest page. */
function sheet(week: number): SheetPage {
  const odors = ["Sandal", "Vanilla", "Pine", "Anise", "Orange", "Patch", "Apple", "Lemon"];
  const rats = [1, 2, 3, 4, 5, 6].map((i) => `remy${i}`);
  const count = { rewarded: "12", administered: "9", thin: true };
  return {
    key: `w${week}:1`,
    week,
    span: "28 Sept – 2 Oct 2026",
    part: 1,
    parts: 1,
    title: "8O-Bdisc",
    cohort: "Batch A",
    sessions: "8O-Bdisc_1 – 8O-Bdisc_5",
    odors: odors.map((name, i) => ({ name, code: String(i) })),
    wells: [
      { label: "Right well ->", span: 4, side: "right" },
      { label: "<- Left well", span: 4, side: "left" },
    ],
    rats,
    weighedOn: "2026-10-02",
    weights: rats.map(() => "312.4"),
    blocks: Array.from({ length: SHEET.sessions(rats.length) }, (_, b) => ({
      tab: ["Mon", "Tue", "Wed", "Thu 1", "Thu 2"][b] ?? "",
      date: "2026-10-02",
      block: {
        sessionId: `s${b}`,
        number: String(b + 1),
        date: "2026-10-02",
        start: "09:00",
        end: "~10:00",
        boxes: "1–6",
        note: "CJ · a summary long enough to run out of its field and be cut off with an ellipsis",
        rows: rats.map(() => ({
          total: { ...count, percent: "100" },
          odors: odors.map(() => count),
          note: "2 runs pooled; false start set aside; a long animal note that will not fit",
        })),
      },
    })),
    notes: ["Mon T+08:00 Box 2: Beam flickers", "Thu 2 09:10:00 Session: swapped the pine vial"],
    minCounted: 10,
  };
}

const count = (html: string, text: string) => html.split(text).length - 1;

describe("the logbook PDF", () => {
  it("renders a long cohort, every page", () => {
    const cohort: DocCohort = forPrint({
      cohortName: "Batch A",
      exportedAt: "06/10/2026, 22:00:00",
      span: "2026-05-01 – 2026-10-02",
      sessions: Array.from({ length: 40 }, (_, i) => session(i + 1)),
      noteCount: 40,
      openFlags: [{ body: "Box 2 beam", tag: "Hardware", scope: "Box 2", from: "2O-Bdisc_40" }],
      sheets: Array.from({ length: 8 }, (_, i) => sheet(i + 1)),
    });
    const html = cohortHtml(cohort);
    expect(count(html, 'class="sheet"')).toBe(8);
    expect(count(html, 'class="session"')).toBe(40);
    expect(count(html, "Beam flickers =&gt; re-seated.")).toBe(40);
  });

  it("renders a week: its sheet, then each session's full log", () => {
    const week: DocWeek = forPrint({
      monday: "2026-09-28",
      span: "28 Sept – 2 Oct 2026",
      sessions: [session(1), session(2), session(3)],
      sheets: [sheet(1)],
    });
    const html = weekHtml(week, "Batch A", "06/10/2026, 22:00:00");
    expect(html.indexOf('class="sheet"')).toBeLessThan(html.indexOf('class="session"'));
    expect(count(html, 'class="session"')).toBe(3);
  });

  it("keeps a name from breaking out of the page it is printed on", () => {
    const week: DocWeek = { monday: "2026-09-28", span: "", sessions: [], sheets: [] };
    const html = weekHtml(week, '"</style><b>', "");
    expect(html).not.toContain("<b>");
    expect(html).toContain("\\22 \\3c /style>\\3c b>");
  });
});
