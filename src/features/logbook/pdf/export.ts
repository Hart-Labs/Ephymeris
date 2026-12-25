/**
 * Exporting the log as a PDF: the document as one HTML string, printed by the shell in a window
 * of its own so a long logbook never stalls the page a session is running on.
 */

import { createElement, type ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { saveFile, slug } from "@/features/analytics/report/capture";
import { REPORT_FONT_CSS } from "@/features/analytics/report/fonts";
import type { ExportTracker } from "@/lib/exports/jobs";
import { shell } from "@/lib/shell";
import type { DocCohort, DocWeek } from "../document";
import { CohortLogbookDocument, WeekLogDocument } from "./documents";
import { FALLBACK_FONT_CSS } from "./fonts";
import PRINT_CSS from "./print.css?raw";

const PDF = { name: "PDF document", extensions: ["pdf"] };

/** Self-contained: everything it draws is inlined, and the policy lets nothing else load. */
function page(title: string, body: ReactElement): string {
  return `<!doctype html>${renderToStaticMarkup(
    createElement(
      "html",
      { lang: "en" },
      createElement(
        "head",
        null,
        createElement("meta", { charSet: "utf-8" }),
        createElement("meta", {
          httpEquiv: "Content-Security-Policy",
          content: "default-src 'none'; style-src 'unsafe-inline'; font-src data:",
        }),
        createElement("title", null, title),
        createElement("style", {
          dangerouslySetInnerHTML: { __html: REPORT_FONT_CSS + FALLBACK_FONT_CSS + PRINT_CSS },
        }),
      ),
      createElement("body", null, body),
    ),
  )}`;
}

export function weekHtml(week: DocWeek, cohortName: string, exportedAt: string): string {
  return page(
    `${cohortName} — week of ${week.span}`,
    createElement(WeekLogDocument, { week, cohortName, exportedAt }),
  );
}

export function cohortHtml(cohort: DocCohort): string {
  return page(`${cohort.cohortName} — logbook`, createElement(CohortLogbookDocument, { cohort }));
}

/** Resolves to the saved path, or null if the operator cancelled. */
export async function exportWeekPdf(
  week: DocWeek,
  cohortName: string,
  exportedAt: string,
  tracker?: ExportTracker,
): Promise<string | null> {
  const pdf = await shell.printPdf(weekHtml(week, cohortName, exportedAt));
  return saveFile(pdf, `${slug(cohortName)}_week_${week.monday}_log.pdf`, PDF, tracker);
}

export async function exportCohortPdf(cohort: DocCohort, tracker?: ExportTracker): Promise<string | null> {
  const pdf = await shell.printPdf(cohortHtml(cohort));
  return saveFile(pdf, `${slug(cohort.cohortName)}_logbook.pdf`, PDF, tracker);
}
