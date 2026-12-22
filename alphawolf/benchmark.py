import concurrent.futures
import hashlib
import io
import json
import math
import multiprocessing as mp
import os
import random
import shutil
import sys
import time

import torch

# Keep direct script execution compatible with package-qualified imports.
if not __package__:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


from alphawolf.checkpoint import checkpoint_dir
from alphawolf.envs.howl_env import HowlEnv
from alphawolf.models.net import AlphaWolfNet
from alphawolf.train import play_episode
from core_engine.graph_logic import GridGraph
from core_engine.profile import RULES
from core_engine.submission import verify_episode


def create_gauntlet(
    fractured_per_tier=1, fracture_min=0.1, fracture_max=0.3, min_size=4, max_size=None
):
    """Returns a list of dicts defining the benchmark boards.

    Dynamically generates benchmark tiers based on max_size (configured from config.json).
    For sizes up to 9: exhaustive rectangular pairs.
    For sizes > 9: all square grids up to max_size plus representative aspect ratios.
    """
    if max_size is None:
        max_size = 9
        try:
            config_path = os.path.join(os.path.dirname(__file__), "config.json")
            if os.path.exists(config_path):
                with open(config_path, encoding="utf-8") as f:
                    cfg = json.load(f)
                max_size = int(cfg.get("self_play_max_grid", 9))
        except Exception:
            max_size = 9

    if max_size <= 9:
        unlocked_tiers = [
            (i, j)
            for i in range(min_size, max_size + 1)
            for j in range(min_size, max_size + 1)
            if i <= j
        ]
    else:
        # Core dense foundation tiers up to 8x8
        tiers = [(i, j) for i in range(min_size, 9) for j in range(min_size, 9) if i <= j]
        # Extended large tiers: all square boards and key rectangular bisection challenges
        for k in range(9, max_size + 1):
            tiers.append((k, k))
            if k % 2 == 0 or k == max_size:
                tiers.append((max(min_size, k // 2), k))
                tiers.append((k - 2, k))
        unlocked_tiers = sorted(list(set(tiers)))

    gauntlet = []

    # We want reproducible randomness for the benchmark so it's a stable metric
    rng = random.Random(42)

    for tier in unlocked_tiers:
        m, n = tier

        # 1. Clean perfect rectangle
        gauntlet.append({"m": m, "n": n, "missing": []})

        # 2. Asymmetric boards
        for _ in range(fractured_per_tier):
            num_missing = rng.randint(
                max(1, int(m * n * fracture_min)), max(2, int(m * n * fracture_max))
            )
            all_coords = [(r, c) for r in range(m) for c in range(n)]
            missing = rng.sample(all_coords, num_missing)
            gauntlet.append({"m": m, "n": n, "missing": missing})

    return gauntlet


def compute_file_sha256(file_path: str) -> str:
    """Computes SHA-256 hash of a file."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_gauntlet_hash(gauntlet_boards: list, num_simulations: int, mcts_batch_size: int) -> str:
    """Computes deterministic hash for a gauntlet configuration."""
    raw = {
        "rules": RULES,
        "boards": gauntlet_boards,
        "num_simulations": num_simulations,
        "mcts_batch_size": mcts_batch_size,
    }
    json_bytes = json.dumps(raw, sort_keys=True).encode("utf-8")
    return hashlib.sha256(json_bytes).hexdigest()


def get_benchmark_meta_path(model_path: str) -> str:
    """Returns the sidecar metadata JSON path for a model checkpoint."""
    base, _ = os.path.splitext(model_path)
    return f"{base}.meta.json"


def board_cells(board):
    m, n = board["m"], board["n"]
    if any(type(side) is not int or not 1 <= side <= 100 for side in (m, n)):
        raise ValueError("Invalid benchmark dimensions")
    cells = {(x, y) for x in range(m) for y in range(n)}
    for x, y in board["missing"]:
        if type(x) is not int or type(y) is not int or (x, y) not in cells:
            raise ValueError("Invalid or repeated missing cell")
        cells.remove((x, y))
    if not cells:
        raise ValueError("Benchmark board is empty")
    return frozenset(cells)


def checked_totals(boards, results):
    """Derive both metrics from replay evidence in gauntlet order."""
    if not boards:
        raise ValueError("Empty gauntlet")
    total = played = 0
    for board, result in zip(boards, results, strict=True):
        actions = result["actions"]
        proof = verify_episode(board_cells(board), actions, claimed_score=result["rank"])
        total += proof.score
        played += sum(action["t"] == "c" for action in actions)
    return total, played


def load_benchmark_cache(
    model_path: str,
    gauntlet_boards: list,
    num_simulations: int = 100,
    mcts_batch_size: int = 1,
) -> tuple[int, int, float] | None:
    """
    Loads cached benchmark results if the model file hash and gauntlet config match.
    """
    if not os.path.exists(model_path):
        return None
    meta_path = get_benchmark_meta_path(model_path)
    if not os.path.exists(meta_path):
        return None
    try:
        with open(meta_path, encoding="utf-8") as f:
            meta = json.load(f)
        if not isinstance(meta, dict):
            return None
        cur_file_hash = compute_file_sha256(model_path)
        cur_gauntlet_hash = compute_gauntlet_hash(gauntlet_boards, num_simulations, mcts_batch_size)
        if (
            meta.get("model_file_sha256") == cur_file_hash
            and meta.get("gauntlet_config_hash") == cur_gauntlet_hash
        ):
            rank, played = checked_totals(gauntlet_boards, meta["results"])
            if (rank, played) == (meta["cumulative_rank"], meta["trajectory_nodes"]):
                return rank, played, float(meta["execution_time"])
    except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        pass
    return None


def save_benchmark_cache(
    model_path: str,
    gauntlet_boards: list,
    results: list,
    execution_time: float,
    num_simulations: int = 100,
    mcts_batch_size: int = 1,
) -> str:
    """
    Atomically saves benchmark evaluation results to sidecar JSON.
    """
    meta_path = get_benchmark_meta_path(model_path)
    os.makedirs(os.path.dirname(os.path.abspath(meta_path)), exist_ok=True)
    cumulative_rank, trajectory_nodes = checked_totals(gauntlet_boards, results)
    payload = {
        "results": results,
        "model_file_sha256": compute_file_sha256(model_path)
        if os.path.exists(model_path)
        else None,
        "gauntlet_config_hash": compute_gauntlet_hash(
            gauntlet_boards, num_simulations, mcts_batch_size
        ),
        "cumulative_rank": cumulative_rank,
        "trajectory_nodes": trajectory_nodes,
        "execution_time": round(execution_time, 2),
        "num_simulations": num_simulations,
        "mcts_batch_size": mcts_batch_size,
        "num_boards": len(gauntlet_boards),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    tmp_path = meta_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    if os.path.exists(meta_path):
        os.replace(tmp_path, meta_path)
    else:
        os.rename(tmp_path, meta_path)
    return meta_path


def evaluate_board_worker(worker_args):
    """
    Worker function to evaluate a single gauntlet board with isolated model instance.
    """
    board, model_bytes, num_simulations, mcts_batch_size = worker_args
    torch.set_num_threads(1)
    local_device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    net = AlphaWolfNet()
    net.load_state_dict(
        torch.load(io.BytesIO(model_bytes), map_location=local_device, weights_only=True)
    )
    net.to(local_device)
    net.eval()

    cells = board_cells(board)
    actions = []
    ranks = []
    for part in GridGraph.from_cells(cells).get_disconnected_subgraphs():
        if len(part.vertices) == 1:
            ranks.append(1)
            continue
        # Initially disconnected pieces share levels. Playing them as a
        # single component would charge unrelated pieces for the first cut.
        env = HowlEnv(board["m"], board["n"], generate=False)
        env.graph = part
        original = frozenset(part.vertices)
        trajectory, rank, records = play_episode(
            net,
            env,
            env._get_obs(),
            num_simulations=num_simulations,
            add_exploration_noise=False,
            batch_size=mcts_batch_size,
            greedy=True,
            enable_perimeter_mask=True,
            enable_bottleneck_mcts=True,
        )
        if not records:
            raise ValueError("Benchmark episode ended without evidence")
        moves = records[0][2]
        if len(trajectory) != sum(a["t"] == "c" for a in moves):
            raise ValueError("Trajectory does not match the recorded moves")
        verify_episode(original, moves, claimed_score=rank)
        ranks.append(rank)
        actions.extend(moves)
    return {"rank": max(ranks), "actions": actions}


def evaluate_model(
    model_path,
    gauntlet_boards,
    num_simulations=100,
    mcts_batch_size=8,
    num_workers=5,
    use_cache=True,
):
    """
    Evaluates a model against a gauntlet of test boards.
    Supports multi-worker parallel execution and persistent caching.
    """
    if not os.path.exists(model_path):
        return float("inf"), float("inf"), 0.0

    if use_cache:
        cached = load_benchmark_cache(model_path, gauntlet_boards, num_simulations, mcts_batch_size)
        if cached is not None:
            return cached

    start_time = time.time()

    # Instantiate the network on CPU to extract state_dict bytes for workers
    net = AlphaWolfNet()
    try:
        from alphawolf.checkpoint import load_checkpoint

        load_checkpoint(model_path, net, device=torch.device("cpu"))
    except Exception as e:
        print(
            f"Warning: Failed to load model weights for {model_path} ({e}). Yielding invalid scores."
        )
        return float("inf"), float("inf"), 0.0

    model_buf = io.BytesIO()
    torch.save(net.state_dict(), model_buf)
    model_bytes = model_buf.getvalue()

    actual_workers = (
        min(num_workers, len(gauntlet_boards)) if num_workers and num_workers > 1 else 1
    )

    tasks = [(board, model_bytes, num_simulations, mcts_batch_size) for board in gauntlet_boards]
    if actual_workers <= 1:
        results = list(map(evaluate_board_worker, tasks))
    else:
        with concurrent.futures.ProcessPoolExecutor(
            max_workers=actual_workers, mp_context=mp.get_context("spawn")
        ) as executor:
            results = list(executor.map(evaluate_board_worker, tasks))

    cumulative_rank, played = checked_totals(gauntlet_boards, results)
    execution_time = time.time() - start_time

    if use_cache:
        save_benchmark_cache(
            model_path,
            gauntlet_boards,
            results,
            execution_time,
            num_simulations,
            mcts_batch_size,
        )

    return cumulative_rank, played, execution_time


_DEFAULT_BEST_MODEL_PATH = os.path.join(
    os.path.dirname(__file__), "models/checkpoints/best_model.pt"
)


class PromotionResult:
    def __init__(
        self,
        promoted: bool,
        status: str,
        new_rank: int | float,
        best_rank: int | float,
        new_nodes: int | float,
        best_nodes: int | float,
        time: float,
    ):
        self.promoted = promoted
        self.status = status  # "PROMOTED", "REJECTED", "BOOTSTRAPPED"
        self.new_rank = new_rank
        self.best_rank = best_rank
        self.new_nodes = new_nodes
        self.best_nodes = best_nodes
        self.time = time

    def __bool__(self):
        return bool(self.promoted)

    def __repr__(self):
        return f"<PromotionResult status={self.status} challenger_rank={self.new_rank} baseline_rank={self.best_rank}>"


def promote_model(
    new_model_path,
    best_model_path=None,
    num_workers=5,
    num_simulations=100,
    mcts_batch_size=8,
    max_size=None,
    logger=None,
):
    """
    Evaluates new_model against best_model using the gauntlet.
    Compare fresh verified scores under the same settings. Sidecars can
    demonstrate feasibility but cannot prove which network played the moves.
    """
    best_model_path = best_model_path or os.path.join(checkpoint_dir(), "best_model.pt")
    gauntlet = create_gauntlet(max_size=max_size)

    def _log(msg):
        if logger:
            logger.log_file_only(msg)
        else:
            print(msg)

    def measure(path):
        result = evaluate_model(
            path,
            gauntlet,
            num_simulations=num_simulations,
            mcts_batch_size=mcts_batch_size,
            num_workers=num_workers,
            use_cache=False,
        )
        if not all(math.isfinite(value) for value in result):
            raise ValueError("Cannot promote with an unavailable benchmark")
        return result

    _log(f"Evaluating Challenger: {new_model_path}...")
    new_rank, new_nodes, new_time = measure(new_model_path)
    if not os.path.exists(best_model_path):
        _log(f"No best_model.pt found. Bootstrapping with {new_model_path}")
        shutil.copy(new_model_path, best_model_path)
        return PromotionResult(
            True, "BOOTSTRAPPED", new_rank, new_rank, new_nodes, new_nodes, new_time
        )
    _log(f"Evaluating Baseline: {best_model_path}...")
    best_rank, best_nodes, best_time = measure(best_model_path)

    _log("--- Benchmark Arena Results ---")
    _log(f"Baseline   -> Rank: {best_rank}, Played moves: {best_nodes}, Time: {best_time:.2f}s")
    _log(f"Challenger -> Rank: {new_rank}, Played moves: {new_nodes}, Time: {new_time:.2f}s")

    promoted = False
    status = "REJECTED"
    if new_rank < best_rank:
        _log("Challenger achieved a STRICTLY BETTER cumulative rank! PROMOTED.")
        promoted = True
        status = "PROMOTED"
    elif new_rank == best_rank:
        if new_nodes < best_nodes:
            _log("Challenger matched rank but played fewer moves! PROMOTED.")
            promoted = True
            status = "PROMOTED"
        else:
            _log("Challenger matched rank but was less efficient. REJECTED.")
            status = "REJECTED"
    else:
        _log("Challenger performed worse. REJECTED.")
        status = "REJECTED"

    if promoted:
        shutil.copy(new_model_path, best_model_path)

    return PromotionResult(promoted, status, new_rank, best_rank, new_nodes, best_nodes, new_time)
