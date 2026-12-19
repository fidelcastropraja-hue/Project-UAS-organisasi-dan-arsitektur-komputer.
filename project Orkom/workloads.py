"""
Controlled Workload Generators for Cache Architecture Experiments.

All workloads produce deterministic lists of word addresses (integers) so that
Direct-Mapped Baseline, 2-Way LRU, FA-LRU v1 (pre-revision), and FA-LRU v2
(post-revision) are evaluated on the exact same memory access streams.
"""

import random
from typing import Dict, List


def generate_sequential_workload(total_words: int = 256, repeats: int = 2) -> List[int]:
    """
    Workload 1: Sequential Streaming.
    Linearly scans `total_words` consecutive word addresses, repeated `repeats` times.
    Tests spatial locality (4 words/block) and large streaming footprint (64 blocks > 16 blocks).
    """
    trace: List[int] = []
    for _ in range(repeats):
        trace.extend(range(total_words))
    return trace


def generate_random_workload(
    num_accesses: int = 512, working_set_words: int = 128, seed: int = 42
) -> List[int]:
    """
    Workload 2: Uniform Random Access.
    Generates `num_accesses` uniformly random word addresses within
    [0, working_set_words), representing 32 distinct blocks (2x cache capacity).
    """
    rng = random.Random(seed)
    return [rng.randrange(0, working_set_words) for _ in range(num_accesses)]


def generate_looping_stride_workload(
    iterations: int = 20, hot_blocks: int = 8
) -> List[int]:
    """
    Workload 3: Looping / Stride Access.
    Repeatedly loops over `hot_blocks` blocks arranged in pairs separated by a
    16-block stride (64 words): (0, 16), (4, 20), (2, 18), (6, 22).
    Because block_addr % 16 collides for each pair, Direct-Mapped suffers
    conflict thrashing, whereas 2-Way Set-Associative accommodates each pair
    in its 2-way sets (sets 0, 4, 2, 6).
    """
    trace: List[int] = []
    # Blocks 0 and 16 -> DM index 0 (conflict!); 2-Way set 0 (fits in 2 ways!)
    # Blocks 4 and 20 -> DM index 4 (conflict!); 2-Way set 4 (fits in 2 ways!)
    # Blocks 2 and 18 -> DM index 2 (conflict!); 2-Way set 2 (fits in 2 ways!)
    # Blocks 6 and 22 -> DM index 6 (conflict!); 2-Way set 6 (fits in 2 ways!)
    target_blocks = [0, 16, 4, 20, 2, 18, 6, 22][:hot_blocks]
    for _ in range(iterations):
        for blk in target_blocks:
            base_word = blk * 4
            trace.append(base_word)
            trace.append(base_word + 1)
    return trace


def generate_mixed_workload() -> List[int]:
    """
    Workload 4: Mixed Workload (Hot Loop + Streaming Pollution + Phase Shift).
    Models realistic mixed workloads matching the project title:
    - Phase 1: Hot working set (blocks 0, 16, 1, 17, 2, 18) repeatedly accessed.
      Pairs (0,16), (1,17), (2,18) collide in Direct-Mapped (mod 16) but coexist
      in 2-Way sets (0, 1, 2). Meanwhile, streaming blocks (32, 40, 48, ...)
      periodically pass through sets 0, 1, 2. Pure LRU suffers a 2-miss cascade
      on every stream intrusion, whereas FA-LRU protects the surviving hot block.
    - Phase 2: Program shifts to a new hot working set (blocks 64, 80, 65, 81, 66, 82)
      on the same sets (0, 1, 2). Without frequency aging (v1), stale Phase-1 blocks
      lock out Phase-2 blocks; with aging + saturating counter (v2), the cache adapts
      cleanly to the new working set.
    """
    trace: List[int] = []

    # Phase 1: Hot loop with intermittent streaming pollution
    phase1_hot = [0, 16, 1, 17, 2, 18]
    stream_blk = 32
    for cycle in range(18):
        for _ in range(2):
            for blk in phase1_hot:
                w = blk * 4
                trace.append(w)
                trace.append(w + 1)
        # Inject streaming pollution blocks mapping to sets 0, 1, 2
        for s in range(3):
            trace.append((stream_blk + s) * 4)
        stream_blk += 8

    # Phase 2: Working-set phase shift on the same cache sets (sets 0, 1, 2)
    phase2_hot = [64, 80, 65, 81, 66, 82]
    stream_blk2 = 128
    for cycle in range(18):
        for _ in range(2):
            for blk in phase2_hot:
                w = blk * 4
                trace.append(w)
                trace.append(w + 1)
        # Occasional streaming access in Phase 2 as well
        if cycle % 2 == 0:
            for s in range(3):
                trace.append((stream_blk2 + s) * 4)
            stream_blk2 += 8

    return trace


def get_all_workloads() -> Dict[str, List[int]]:
    """Return all controlled workloads in execution order."""
    return {
        "1. Sequential": generate_sequential_workload(),
        "2. Random": generate_random_workload(),
        "3. Looping/Stride": generate_looping_stride_workload(),
        "4. Mixed (Loop+Pollute+Shift)": generate_mixed_workload(),
    }
