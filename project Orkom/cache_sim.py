"""
Cache Memory Simulator (Python 3 Standard Library Only).

Implements:
1. DirectMappedCache (Baseline): 16 blocks, 4 words/block, 1 tag comparator.
2. TwoWaySetAssociativeCache (Proposed C6): 8 sets x 2 ways = 16 blocks,
   4 words/block, 2 tag comparators, Frequency-Aware LRU (FA-LRU) replacement.

Supports both:
- v1 (pre-revision FA-LRU): unbounded frequency counter, high frequency weight, no aging.
- v2 (post-revision FA-LRU): 3-bit saturating counter (max_freq=7) and
  periodic frequency aging to bound hardware cost and prevent stale lock-in.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass
class CacheLine:
    """Represents a single cache line/block with metadata for replacement."""

    valid: bool = False
    tag: int = -1
    last_used: int = 0
    freq: int = 0


class BaseCache:
    """Shared base class for cache statistics, addressing, and AMAT calculation."""

    def __init__(
        self,
        num_blocks: int = 16,
        block_size: int = 4,
        hit_time_cycles: float = 1.0,
        miss_penalty_cycles: float = 20.0,
        comparators: int = 1,
    ) -> None:
        if num_blocks <= 0 or block_size <= 0:
            raise ValueError("num_blocks and block_size must be positive integers.")
        self.num_blocks = num_blocks
        self.block_size = block_size
        self.hit_time_cycles = hit_time_cycles
        self.miss_penalty_cycles = miss_penalty_cycles
        self.comparators = comparators

        self.access_count = 0
        self.hits = 0
        self.misses = 0
        self.compulsory_misses = 0
        self.conflict_capacity_misses = 0
        self.evictions = 0
        self._seen_blocks: set[int] = set()

    def _decompose_address(self, address: int) -> Tuple[int, int]:
        """Convert word address to (block_address, word_offset)."""
        if address < 0:
            raise ValueError(f"Address must be non-negative, got {address}.")
        block_addr = address // self.block_size
        offset = address % self.block_size
        return block_addr, offset

    def _record_miss_type(self, block_addr: int) -> str:
        """Classify miss into compulsory (cold) or conflict/capacity."""
        if block_addr not in self._seen_blocks:
            self._seen_blocks.add(block_addr)
            self.compulsory_misses += 1
            return "COLD_MISS"
        self.conflict_capacity_misses += 1
        return "CONFLICT_MISS"

    def hit_rate(self) -> float:
        """Return cache hit rate as a percentage (0.0 - 100.0)."""
        if self.access_count == 0:
            return 0.0
        return (self.hits / self.access_count) * 100.0

    def miss_rate(self) -> float:
        """Return cache miss rate as a percentage (0.0 - 100.0)."""
        if self.access_count == 0:
            return 0.0
        return (self.misses / self.access_count) * 100.0

    def amat(self) -> float:
        """
        Return Average Memory Access Time (AMAT) in abstract model cycles.
        Returns 0.0 when no accesses have occurred.
        """
        if self.access_count == 0:
            return 0.0
        miss_ratio = self.misses / self.access_count
        return self.hit_time_cycles + (miss_ratio * self.miss_penalty_cycles)

    def stats(self) -> Dict[str, float | int]:
        """Return a summary dictionary of all measured metrics."""
        return {
            "accesses": self.access_count,
            "hits": self.hits,
            "misses": self.misses,
            "cold_misses": self.compulsory_misses,
            "conflict_capacity_misses": self.conflict_capacity_misses,
            "evictions": self.evictions,
            "hit_rate_pct": round(self.hit_rate(), 2),
            "miss_rate_pct": round(self.miss_rate(), 2),
            "amat_cycles": round(self.amat(), 3),
            "comparators": self.comparators,
        }


class DirectMappedCache(BaseCache):
    """Baseline Direct-Mapped Cache: 16 blocks, 4 words per block, 1 comparator."""

    def __init__(
        self,
        num_blocks: int = 16,
        block_size: int = 4,
        hit_time_cycles: float = 1.0,
        miss_penalty_cycles: float = 20.0,
    ) -> None:
        super().__init__(
            num_blocks=num_blocks,
            block_size=block_size,
            hit_time_cycles=hit_time_cycles,
            miss_penalty_cycles=miss_penalty_cycles,
            comparators=1,
        )
        self.lines: List[CacheLine] = [CacheLine() for _ in range(num_blocks)]

    def access(self, address: int) -> str:
        """
        Simulate a single memory word read at `address`.
        Returns 'HIT', 'COLD_MISS', or 'CONFLICT_MISS'.
        """
        block_addr, _ = self._decompose_address(address)
        index = block_addr % self.num_blocks
        tag = block_addr // self.num_blocks

        self.access_count += 1
        line = self.lines[index]

        if line.valid and line.tag == tag:
            self.hits += 1
            line.last_used = self.access_count
            line.freq += 1
            return "HIT"

        self.misses += 1
        miss_kind = self._record_miss_type(block_addr)

        if line.valid:
            self.evictions += 1

        line.valid = True
        line.tag = tag
        line.last_used = self.access_count
        line.freq = 1
        return miss_kind


class TwoWaySetAssociativeCache(BaseCache):
    """
    Proposed 2-Way Set-Associative Cache with Frequency-Aware LRU (FA-LRU).

    Total capacity equals Direct-Mapped baseline (8 sets x 2 ways = 16 blocks,
    4 words per block).

    FA-LRU Retention Score for each way in a full set:
        retention_score = recency_rank + (freq_weight * line.freq)
    where recency_rank = 0 for the LRU way and 1 for the MRU way.
    The way with the lower retention_score is evicted (tie-breaker: LRU way).

    Parameters supporting pre-revision (v1) vs post-revision (v2):
    - max_freq: None for unbounded (v1), or e.g. 7 for 3-bit saturating counter (v2).
    - freq_weight: Weight given to frequency relative to recency rank.
    - aging_interval: None for no aging (v1), or integer period N (v2) where all
      valid frequencies are halved (freq = freq // 2) every N accesses.
    - policy: 'fa_lru' (default) or 'lru' (ablation baseline with pure LRU).
    """

    def __init__(
        self,
        num_sets: int = 8,
        ways: int = 2,
        block_size: int = 4,
        hit_time_cycles: float = 1.15,
        miss_penalty_cycles: float = 20.0,
        policy: str = "fa_lru",
        freq_weight: float = 1.5,
        max_freq: Optional[int] = 7,
        aging_interval: Optional[int] = 32,
    ) -> None:
        if ways != 2:
            raise ValueError("TwoWaySetAssociativeCache requires ways == 2.")
        if policy not in ("fa_lru", "lru"):
            raise ValueError("policy must be 'fa_lru' or 'lru'.")

        super().__init__(
            num_blocks=num_sets * ways,
            block_size=block_size,
            hit_time_cycles=hit_time_cycles,
            miss_penalty_cycles=miss_penalty_cycles,
            comparators=ways,
        )
        self.num_sets = num_sets
        self.ways = ways
        self.policy = policy
        self.freq_weight = 0.0 if policy == "lru" else freq_weight
        self.max_freq = max_freq
        self.aging_interval = aging_interval

        self.sets: List[List[CacheLine]] = [
            [CacheLine() for _ in range(ways)] for _ in range(num_sets)
        ]

    def _increment_freq(self, line: CacheLine) -> None:
        if self.max_freq is None:
            line.freq += 1
        elif line.freq < self.max_freq:
            line.freq += 1

    def _apply_aging_if_due(self) -> None:
        if self.aging_interval is None or self.aging_interval <= 0:
            return
        if self.access_count % self.aging_interval == 0:
            for cache_set in self.sets:
                for line in cache_set:
                    if line.valid:
                        line.freq = line.freq // 2

    def _select_victim_way(self, cache_set: List[CacheLine]) -> int:
        """Select victim way index (0 or 1) in a full 2-way set."""
        w0, w1 = cache_set[0], cache_set[1]

        # Determine recency rank: 0 for LRU, 1 for MRU
        if w0.last_used <= w1.last_used:
            recency = (0, 1)
            lru_way = 0
        else:
            recency = (1, 0)
            lru_way = 1

        if self.policy == "lru":
            return lru_way

        score0 = recency[0] + self.freq_weight * w0.freq
        score1 = recency[1] + self.freq_weight * w1.freq

        if score0 < score1:
            return 0
        if score1 < score0:
            return 1
        return lru_way

    def access(self, address: int) -> str:
        """
        Simulate a single memory word read at `address`.
        Returns 'HIT', 'COLD_MISS', or 'CONFLICT_MISS'.
        """
        block_addr, _ = self._decompose_address(address)
        set_index = block_addr % self.num_sets
        tag = block_addr // self.num_sets

        self.access_count += 1
        cache_set = self.sets[set_index]

        # 1. Parallel tag check across both ways (2 comparators)
        for line in cache_set:
            if line.valid and line.tag == tag:
                self.hits += 1
                line.last_used = self.access_count
                self._increment_freq(line)
                self._apply_aging_if_due()
                return "HIT"

        # 2. Miss handling
        self.misses += 1
        miss_kind = self._record_miss_type(block_addr)

        # Look for an empty slot first
        target_way: Optional[int] = None
        for idx, line in enumerate(cache_set):
            if not line.valid:
                target_way = idx
                break

        # If set is full, evict victim according to FA-LRU / LRU
        if target_way is None:
            target_way = self._select_victim_way(cache_set)
            self.evictions += 1

        victim = cache_set[target_way]
        victim.valid = True
        victim.tag = tag
        victim.last_used = self.access_count
        victim.freq = 1

        self._apply_aging_if_due()
        return miss_kind

    def run_trace(self, trace: List[int]) -> Dict[str, float | int]:
        """Run a full address trace and return summary metrics."""
        for addr in trace:
            self.access(addr)
        return self.stats()


def run_trace(cache: BaseCache, trace: List[int]) -> Dict[str, float | int]:
    """Helper function to run an address trace on any BaseCache subclass."""
    for addr in trace:
        cache.access(addr)  # type: ignore[attr-defined]
    return cache.stats()
