"""
Functional & Edge-Case Verification Suite (7 Mandatory Scenarios).

Run directly with:
    python test_functional.py
"""

from cache_sim import DirectMappedCache, TwoWaySetAssociativeCache


def test_1_cold_miss() -> None:
    """Scenario 1: First access to an empty block must produce COLD_MISS and load the block."""
    dm = DirectMappedCache()
    tw = TwoWaySetAssociativeCache()

    assert dm.access(0) == "COLD_MISS", "DM first access should be COLD_MISS"
    assert tw.access(0) == "COLD_MISS", "2-Way first access should be COLD_MISS"
    assert dm.compulsory_misses == 1
    assert tw.compulsory_misses == 1
    assert dm.lines[0].valid is True and dm.lines[0].tag == 0
    assert tw.sets[0][0].valid is True and tw.sets[0][0].tag == 0


def test_2_cache_hit_and_spatial_locality() -> None:
    """Scenario 2: Accessing same word or sibling words in a 4-word block produces HIT."""
    dm = DirectMappedCache()
    tw = TwoWaySetAssociativeCache()

    # Load block 0 (words 0, 1, 2, 3)
    assert dm.access(0) == "COLD_MISS"
    assert tw.access(0) == "COLD_MISS"

    for word in (0, 1, 2, 3):
        assert dm.access(word) == "HIT", f"DM word {word} in block 0 should HIT"
        assert tw.access(word) == "HIT", f"2-Way word {word} in block 0 should HIT"

    assert dm.hits == 4 and dm.misses == 1
    assert tw.hits == 4 and tw.misses == 1


def test_3_conflict_miss_direct_mapped() -> None:
    """
    Scenario 3: Two blocks mapping to index 0 in Direct-Mapped (block 0 and block 16)
    cause repeated CONFLICT_MISS in Direct-Mapped, while coexisting in 2-Way Set 0.
    """
    dm = DirectMappedCache()
    tw = TwoWaySetAssociativeCache()

    # Word 0 -> block 0; Word 64 -> block 16 (both map to DM index 0 and 2-Way set 0)
    assert dm.access(0) == "COLD_MISS"
    assert dm.access(64) == "COLD_MISS"
    # Block 0 was evicted by block 16 -> accessing word 0 again is a CONFLICT_MISS in DM
    assert dm.access(0) == "CONFLICT_MISS"
    assert dm.evictions == 2

    # In 2-Way Set-Associative, block 0 and block 16 occupy way 0 and way 1 of set 0
    assert tw.access(0) == "COLD_MISS"
    assert tw.access(64) == "COLD_MISS"
    assert tw.access(0) == "HIT"
    assert tw.access(64) == "HIT"
    assert tw.evictions == 0


def test_4_second_slot_placement_two_way() -> None:
    """
    Scenario 4: When Way 0 of a set is occupied, a second distinct block in the same set
    must be placed into Way 1 without evicting Way 0.
    """
    tw = TwoWaySetAssociativeCache()

    # Block 0 (word 0) -> Set 0, Tag 0 -> goes to Way 0
    assert tw.access(0) == "COLD_MISS"
    # Block 8 (word 32) -> Set 0, Tag 1 -> goes to Way 1
    assert tw.access(32) == "COLD_MISS"

    assert tw.sets[0][0].valid is True and tw.sets[0][0].tag == 0
    assert tw.sets[0][1].valid is True and tw.sets[0][1].tag == 1
    assert tw.evictions == 0


def test_5_empty_cache_zero_access() -> None:
    """
    Scenario 5: Empty cache with 0 accesses must safely report 0.0 metrics
    without ZeroDivisionError and all lines invalid.
    """
    dm = DirectMappedCache()
    tw = TwoWaySetAssociativeCache()

    for cache in (dm, tw):
        assert cache.access_count == 0
        assert cache.hit_rate() == 0.0
        assert cache.miss_rate() == 0.0
        assert cache.amat() == 0.0
        s = cache.stats()
        assert s["hits"] == 0 and s["misses"] == 0

    assert all(not line.valid for line in dm.lines)
    assert all(not line.valid for cset in tw.sets for line in cset)


def test_6_full_eviction_fa_lru() -> None:
    """
    Scenario 6: Full-set eviction under FA-LRU must protect a high-frequency block
    even if it is the LRU way, evicting the low-frequency MRU streaming block instead;
    and under v2 aging/saturation, frequency does not exceed max_freq=7.
    """
    tw = TwoWaySetAssociativeCache(
        freq_weight=1.5, max_freq=7, aging_interval=32
    )

    # Access block 0 (word 0, set 0, tag 0) 5 times -> freq = 5 (Way 0)
    assert tw.access(0) == "COLD_MISS"
    for _ in range(4):
        assert tw.access(0) == "HIT"
    assert tw.sets[0][0].freq == 5

    # Access block 8 (word 32, set 0, tag 1) once -> freq = 1, MRU (Way 1)
    assert tw.access(32) == "COLD_MISS"
    assert tw.sets[0][1].freq == 1

    # Now set 0 is full:
    # Way 0 (tag 0): recency=0 (LRU), freq=5 -> score = 0 + 1.5*5 = 7.5
    # Way 1 (tag 1): recency=1 (MRU), freq=1 -> score = 1 + 1.5*1 = 2.5
    # Accessing block 16 (word 64, set 0, tag 2) must evict Way 1 (tag 1), keeping Way 0 (tag 0)!
    assert tw.access(64) == "COLD_MISS"
    assert tw.evictions == 1
    assert tw.sets[0][0].tag == 0, "Hot block (tag 0) must be protected by FA-LRU"
    assert tw.sets[0][1].tag == 2, "Transient block (tag 1) should be evicted for tag 2"

    # Also verify saturating counter cap at max_freq=7
    for _ in range(12):
        tw.access(0)
    assert tw.sets[0][0].freq <= 7, "v2 saturating counter must not exceed max_freq=7"


def test_7_aging_and_phase_shift() -> None:
    """
    Scenario 7: Periodic frequency aging must decay stale Phase-1 hot blocks so
    both Phase-2 blocks (tag 2 and tag 3) can coexist in Set 0 after a phase shift.
    Must PASS with aging enabled and FAIL when aging is disabled.
    """
    tw = TwoWaySetAssociativeCache(
        freq_weight=1.5, max_freq=7, aging_interval=16
    )

    # Phase 1: saturate both ways in Set 0 with tag 0 and tag 1
    for _ in range(7):
        tw.access(0)   # Set 0, tag 0
    for _ in range(7):
        tw.access(32)  # Set 0, tag 1

    # Phase 2: alternate tag 2 (word 64) and tag 3 (word 96) in Set 0
    for _ in range(20):
        tw.access(64)
        tw.access(96)

    assert {line.tag for line in tw.sets[0] if line.valid} == {2, 3}, (
        "Both Phase-2 blocks (tag 2 and tag 3) must occupy Set 0 after aging decays Phase-1 blocks"
    )


def run_all_tests() -> None:
    tests = [
        ("Test 1: Cold Miss", test_1_cold_miss),
        ("Test 2: Cache Hit & Spatial Locality", test_2_cache_hit_and_spatial_locality),
        ("Test 3: Conflict Miss on Direct-Mapped", test_3_conflict_miss_direct_mapped),
        ("Test 4: Second-Slot Placement in 2-Way", test_4_second_slot_placement_two_way),
        ("Test 5: Empty Cache (0 Accesses)", test_5_empty_cache_zero_access),
        ("Test 6: Full Eviction Under FA-LRU Rules", test_6_full_eviction_fa_lru),
        ("Test 7: Periodic Aging & Phase Shift", test_7_aging_and_phase_shift),
    ]
    print("Running 7 Functional & Edge-Case Tests...")
    for name, fn in tests:
        fn()
        print(f"  [PASS] {name}")
    print("All 7 functional test scenarios PASSED.")


if __name__ == "__main__":
    run_all_tests()
