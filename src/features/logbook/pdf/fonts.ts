/** Faces for what the latin subsets lack: accented names (Łukasz) and Greek (ΔF/F, τ) in notes. */

import interExt from "@fontsource/inter/files/inter-latin-ext-400-normal.woff2?inline";
import interGreek from "@fontsource/inter/files/inter-greek-400-normal.woff2?inline";

import { fontFace } from "@/features/analytics/report/fonts";

export const FALLBACK_FONT_CSS =
  fontFace("Inter Latin Ext", 400, interExt) + fontFace("Inter Greek", 400, interGreek);
