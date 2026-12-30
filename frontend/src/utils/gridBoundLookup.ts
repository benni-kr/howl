// Generated from core_engine.grid_bounds by python -m tools.grid_bounds.
import catalog from "./gridBounds.json";

export const MAX_GRID_SIDE = catalog.maxSide;

export function isGridSide(size: number): boolean {
  return Number.isInteger(size) && size >= 1 && size <= MAX_GRID_SIDE;
}

export function parseGridSide(value: string): number | null {
  const size = Number(value);
  return /^\d+$/.test(value) && isGridSide(size) ? size : null;
}

export function getLowerBound(m: number, n: number): number {
  const width = Math.min(m, n);
  const length = Math.max(m, n);
  if (!isGridSide(m) || !isGridSide(n)) {
    throw new RangeError("Grid dimensions outside the bounds catalog");
  }
  return catalog.rows[width - 1][length - width];
}

export function boundGap(m: number, n: number, rank: number): number | null {
  const lower = getLowerBound(m, n);
  return Number.isInteger(rank) && lower <= rank && rank <= m * n ? rank - lower : null;
}
