/**
 * The webview's one way to the desktop shell.
 *
 * Chosen once, at load: Electron when its preload exposed a bridge,
 * and no shell in a plain browser or a unit test.
 */

import { electronBridge, electronShell } from "./electron";
import { noShell } from "./none";
import type { Shell } from "./types";

function pick(): Shell {
  const bridge = electronBridge();
  return bridge ? electronShell(bridge) : noShell;
}

export const shell: Shell = pick();

export type { DragRegionProps, FileFilter, Shell, SidecarEndpoint, UpdateInfo } from "./types";
