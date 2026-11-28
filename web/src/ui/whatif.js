// What-if panel: edit one reading, see the queue re-rank. Task: docs/tasks/03_whatif_panel.md
// Uses the simplified in-browser lite model (manual.js), NOT full Septris; the UI must say so.
import { liteRisk, liteReasons } from "../manual.js";

// Pure: re-rank all beds with lite risk; `edited` replaces one bed's values.
// Returns [{ bed, risk, rank, prevRank }] sorted by risk desc.
export function rerank(bedValues, edited, lite) {
  void liteRisk; void liteReasons;
  throw new Error("TODO");
}

export function mountWhatIf(root, { data, lite, bed, slot }) {
  throw new Error("TODO");
}
