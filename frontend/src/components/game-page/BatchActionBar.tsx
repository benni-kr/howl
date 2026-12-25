import type { ShortcutPlan } from "../../utils/shortcutPlan";

type BatchActionBarProps = {
  plan: ShortcutPlan;
  isExecuting: boolean;
  rankColorHex: string;
  onDeleteDuplicates: () => void;
  onDeleteSubgraphs: () => void;
  onAutoSolve: () => void;
};

export function BatchActionBar({
  plan,
  isExecuting,
  rankColorHex,
  onDeleteDuplicates,
  onDeleteSubgraphs,
  onAutoSolve,
}: BatchActionBarProps) {
  const {
    solvableTargets,
    duplicateTargets,
    subgraphTargets,
    maxResultingRank,
    allStrictlyOptimal,
  } = plan;
  if (
    isExecuting ||
    (solvableTargets.length <= 1 && !duplicateTargets.length && !subgraphTargets.length)
  )
    return null;

  const style = { background: rankColorHex, color: "var(--bg-main)" };
  return (
    <div className="batch-action-bar">
      {duplicateTargets.length > 0 && (
        <button className="dynamic-btn" style={style} onClick={onDeleteDuplicates}>
          🪞 Delete Duplicates
        </button>
      )}
      {subgraphTargets.length > 0 && (
        <button className="dynamic-btn" style={style} onClick={onDeleteSubgraphs}>
          ⊇ Delete Subgraphs
        </button>
      )}
      {solvableTargets.length > 1 && (
        <button className="dynamic-btn" style={style} onClick={onAutoSolve}>
          {allStrictlyOptimal ? "🧮" : "🪄"} Auto-Solve All (Max Rank → {maxResultingRank})
        </button>
      )}
    </div>
  );
}
