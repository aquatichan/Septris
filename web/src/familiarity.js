// "This patient looks unlike our training data" — same rule as api/engine.py score():
// per variable outside training [q01, q99]; >= 2 outside -> unfamiliar_pattern;
// key inputs missing -> insufficient_data; else within_validated_range.
// Task: docs/tasks/04_small_items.md#4-familiarity-warning

// ranges: { variable: [q01, q99] } — from the frozen bundle via septris.json meta.familiarity (or lite.json if identical).
// Returns { status, outside: [{ variable, value, lo, hi }], missing: [variable] }.
export function familiarity(values, ranges) {
  throw new Error("TODO");
}

export const MESSAGE = "This patient looks unlike our training data. Don't lean on this rank.";
