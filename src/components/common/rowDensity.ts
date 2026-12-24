import { createContext, useContext } from "react";

/**
 * How a labelled row arranges itself: `"inline"` puts the control on the right, `"stacked"` beneath
 * the label, for a rail too narrow for both.
 *
 * A context rather than a prop, so `SpecField`, between the surface and the row, needs no changes.
 */
export type RowDensity = "inline" | "stacked";

export const RowDensityContext = createContext<RowDensity>("inline");

export function useRowDensity(): RowDensity {
  return useContext(RowDensityContext);
}
