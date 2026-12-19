"""
Experiment Runner for Cache Memory Optimization Study.

Compares:
1. Direct-Mapped Baseline (16 blocks, 1 comparator, hit_time=1.0)
2. 2-Way Set-Associative Pure LRU (Ablation reference, 2 comparators, hit_time=1.15)
3. 2-Way FA-LRU v1 (Pre-Revision: unbounded freq, freq_weight=2.0, no aging)
4. 2-Way FA-LRU v2 (Post-Revision: 3-bit saturating max_freq=7, freq_weight=1.5, aging_interval=32)

Also includes:
- Ablation & sensitivity sweep on Workload 4 (Mixed) isolating saturation vs aging vs weight.
- 200-seed Random workload robustness evaluation (seeds 0..199).

Explicit Model Assumptions:
- Capacity: 16 blocks total (64 words total, block_size = 4 words) across all designs.
- Hit time: 1.0 model cycle (Direct-Mapped), 1.15 model cycles (2-Way Set-Associative).
- Miss penalty: 20.0 model cycles (abstract model cycles, NOT physical wall-clock time).
- AMAT = Hit_Time + (Miss_Ratio * Miss_Penalty).
"""

from typing import Callable, Dict, List, Tuple

from cache_sim import BaseCache, DirectMappedCache, TwoWaySetAssociativeCache, run_trace
from workloads import generate_mixed_workload, generate_random_workload, get_all_workloads


def build_models() -> List[Tuple[str, Callable[[], BaseCache]]]:
    """Return ordered list of (model_label, factory_fn)."""
    return [
        (
            "Direct-Mapped (Baseline)",
            lambda: DirectMappedCache(
                num_blocks=16,
                block_size=4,
                hit_time_cycles=1.0,
                miss_penalty_cycles=20.0,
            ),
        ),
        (
            "2-Way LRU (Ablation)",
            lambda: TwoWaySetAssociativeCache(
                num_sets=8,
                ways=2,
                block_size=4,
                hit_time_cycles=1.15,
                miss_penalty_cycles=20.0,
                policy="lru",
            ),
        ),
        (
            "2-Way FA-LRU v1 (Pre-Rev)",
            lambda: TwoWaySetAssociativeCache(
                num_sets=8,
                ways=2,
                block_size=4,
                hit_time_cycles=1.15,
                miss_penalty_cycles=20.0,
                policy="fa_lru",
                freq_weight=2.0,
                max_freq=None,
                aging_interval=None,
            ),
        ),
        (
            "2-Way FA-LRU v2 (Post-Rev)",
            lambda: TwoWaySetAssociativeCache(
                num_sets=8,
                ways=2,
                block_size=4,
                hit_time_cycles=1.15,
                miss_penalty_cycles=20.0,
                policy="fa_lru",
                freq_weight=1.5,
                max_freq=7,
                aging_interval=32,
            ),
        ),
    ]


def run_all_experiments() -> Dict[str, Dict[str, Dict[str, float | int]]]:
    """Run every model across all controlled workloads and return nested results."""
    workloads = get_all_workloads()
    models = build_models()
    results: Dict[str, Dict[str, Dict[str, float | int]]] = {}

    for wl_name, trace in workloads.items():
        results[wl_name] = {}
        for model_name, factory in models:
            cache = factory()
            results[wl_name][model_name] = run_trace(cache, trace)

    return results


def run_mixed_ablation() -> List[Tuple[str, Dict[str, float | int]]]:
    """Isolate the effect of saturation, aging, aging interval, and weight on Mixed."""
    mixed = generate_mixed_workload()
    variants: List[Tuple[str, Callable[[], BaseCache]]] = [
        ("v1 (w=2.0, no sat, no age)", lambda: TwoWaySetAssociativeCache(freq_weight=2.0, max_freq=None, aging_interval=None)),
        ("Sat-Only (w=1.5, max_freq=7)", lambda: TwoWaySetAssociativeCache(freq_weight=1.5, max_freq=7, aging_interval=None)),
        ("Aging-Only (w=1.5, age=32)", lambda: TwoWaySetAssociativeCache(freq_weight=1.5, max_freq=None, aging_interval=32)),
        ("v2 (w=1.5, sat=7, age=32)", lambda: TwoWaySetAssociativeCache(freq_weight=1.5, max_freq=7, aging_interval=32)),
        ("Blend (w=0.5, sat=7, age=32)", lambda: TwoWaySetAssociativeCache(freq_weight=0.5, max_freq=7, aging_interval=32)),
        ("Fast-Aging (w=1.5, sat=7, age=16)", lambda: TwoWaySetAssociativeCache(freq_weight=1.5, max_freq=7, aging_interval=16)),
        ("Slow-Aging (w=1.5, sat=7, age=64)", lambda: TwoWaySetAssociativeCache(freq_weight=1.5, max_freq=7, aging_interval=64)),
    ]
    return [(label, run_trace(factory(), mixed)) for label, factory in variants]


def run_random_multiseed(num_seeds: int = 200) -> List[Tuple[str, float, float]]:
    """Evaluate Random workload across `num_seeds` seeds to avoid single-seed bias."""
    models = build_models()
    totals: Dict[str, Tuple[float, float]] = {name: (0.0, 0.0) for name, _ in models}

    for seed in range(num_seeds):
        trace = generate_random_workload(seed=seed)
        for name, factory in models:
            stats = run_trace(factory(), trace)
            h_sum, a_sum = totals[name]
            totals[name] = (h_sum + float(stats["hit_rate_pct"]), a_sum + float(stats["amat_cycles"]))

    return [
        (name, round(totals[name][0] / num_seeds, 2), round(totals[name][1] / num_seeds, 3))
        for name, _ in models
    ]


def print_results_table(results: Dict[str, Dict[str, Dict[str, float | int]]]) -> None:
    """Print formatted comparison tables to stdout."""
    print("=" * 112)
    print("CACHE MEMORY SIMULATION RESULTS (Capacity = 16 Blocks, Block Size = 4 Words)")
    print("Model Assumptions: HitTime_DM = 1.0 cyc | HitTime_2Way = 1.15 cyc | MissPenalty = 20.0 cyc")
    print("=" * 112)

    header = (
        f"{'Model':<27} | {'Acc':>5} | {'Hits':>5} | {'Miss':>5} | "
        f"{'Cold':>4} | {'Conf+Cap':>8} | {'Hit%':>6} | {'Miss%':>6} | "
        f"{'AMAT':>6} | {'Cmp':>3}"
    )

    for wl_name, model_stats in results.items():
        print(f"\nWorkload: {wl_name}")
        print("-" * 112)
        print(header)
        print("-" * 112)
        for model_name, s in model_stats.items():
            print(
                f"{model_name:<27} | {s['accesses']:>5} | {s['hits']:>5} | {s['misses']:>5} | "
                f"{s['cold_misses']:>4} | {s['conflict_capacity_misses']:>8} | "
                f"{s['hit_rate_pct']:>5.2f}% | {s['miss_rate_pct']:>5.2f}% | "
                f"{s['amat_cycles']:>6.3f} | {s['comparators']:>3}"
            )

    print("\n" + "=" * 112)
    print("REVISION COMPARISON SUMMARY: FA-LRU v1 (Pre-Revision) vs FA-LRU v2 (Post-Revision)")
    print("=" * 112)
    print(f"{'Workload':<32} | {'v1 Hit%':>8} | {'v2 Hit%':>8} | {'Delta (pp)':>10} | {'v1 AMAT':>8} | {'v2 AMAT':>8}")
    print("-" * 112)
    for wl_name, model_stats in results.items():
        v1 = model_stats["2-Way FA-LRU v1 (Pre-Rev)"]
        v2 = model_stats["2-Way FA-LRU v2 (Post-Rev)"]
        delta_pp = float(v2["hit_rate_pct"]) - float(v1["hit_rate_pct"])
        print(
            f"{wl_name:<32} | {v1['hit_rate_pct']:>7.2f}% | {v2['hit_rate_pct']:>7.2f}% | "
            f"{delta_pp:>+9.2f} | {v1['amat_cycles']:>8.3f} | {v2['amat_cycles']:>8.3f}"
        )

    print("\n" + "=" * 112)
    print("ABLATION & SENSITIVITY SWEEP ON MIXED WORKLOAD (945 Accesses)")
    print("=" * 112)
    print(f"{'Variant':<36} | {'Hits':>5} | {'Miss':>5} | {'Hit%':>7} | {'AMAT':>7}")
    print("-" * 112)
    for label, s in run_mixed_ablation():
        print(
            f"{label:<36} | {s['hits']:>5} | {s['misses']:>5} | "
            f"{s['hit_rate_pct']:>6.2f}% | {s['amat_cycles']:>7.3f}"
        )

    print("\n" + "=" * 112)
    print("RANDOM WORKLOAD ROBUSTNESS (Mean Across 200 Seeds: 0..199)")
    print("=" * 112)
    print(f"{'Model':<27} | {'Mean Hit%':>10} | {'Mean AMAT (cyc)':>16}")
    print("-" * 112)
    for name, mean_hit, mean_amat in run_random_multiseed(200):
        print(f"{name:<27} | {mean_hit:>9.2f}% | {mean_amat:>16.3f}")


if __name__ == "__main__":
    all_results = run_all_experiments()
    print_results_table(all_results)
