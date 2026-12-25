/**
 * An HTML document printed to PDF in a hidden window: its own process, with no scripts and no
 * bridge. It arrives through a file because a long logbook is more than a data URL may hold.
 */

import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { join } from "node:path";

import { app, BrowserWindow } from "electron";

export async function printPdf(html: string): Promise<Uint8Array> {
  const folder = await mkdtemp(join(app.getPath("temp"), "ephymeris-print-"));
  const window = new BrowserWindow({ show: false, webPreferences: { sandbox: true, javascript: false } });
  try {
    const file = join(folder, "document.html");
    await writeFile(file, html);
    await window.loadFile(file);
    return await window.webContents.printToPDF({ preferCSSPageSize: true, printBackground: true });
  } finally {
    window.destroy();
    await rm(folder, { recursive: true, force: true });
  }
}
