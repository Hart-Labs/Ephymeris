/**
 * The report sheet's fonts, inlined as data URLs by Vite's `?inline`. The rasterized sheet is a
 * separate document that cannot load external resources.
 *
 * Letting `modern-screenshot` fetch them would base64 some eighty files, and in a packaged build a
 * failed `app://` fetch would silently set the PNG in Times New Roman.
 */

import interRegular from "@fontsource/inter/files/inter-latin-400-normal.woff2?inline";
import interMedium from "@fontsource/inter/files/inter-latin-500-normal.woff2?inline";
import interSemiBold from "@fontsource/inter/files/inter-latin-600-normal.woff2?inline";
import monoRegular from "@fontsource/jetbrains-mono/files/jetbrains-mono-latin-400-normal.woff2?inline";
import monoMedium from "@fontsource/jetbrains-mono/files/jetbrains-mono-latin-500-normal.woff2?inline";
import displayMedium from "@fontsource/space-grotesk/files/space-grotesk-latin-500-normal.woff2?inline";
import displaySemiBold from "@fontsource/space-grotesk/files/space-grotesk-latin-600-normal.woff2?inline";
import displayBold from "@fontsource/space-grotesk/files/space-grotesk-latin-700-normal.woff2?inline";

function face(family: string, weight: number, src: string): string {
  return `@font-face{font-family:"${family}";font-style:normal;font-weight:${weight};font-display:block;src:url(${src}) format("woff2")}`;
}

/** The eight faces `styles/fonts.ts` declares, latin subset only. */
export const REPORT_FONT_CSS = [
  face("Inter", 400, interRegular),
  face("Inter", 500, interMedium),
  face("Inter", 600, interSemiBold),
  face("JetBrains Mono", 400, monoRegular),
  face("JetBrains Mono", 500, monoMedium),
  face("Space Grotesk", 500, displayMedium),
  face("Space Grotesk", 600, displaySemiBold),
  face("Space Grotesk", 700, displayBold),
].join("");
