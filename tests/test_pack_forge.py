# Collectible Pack Forge - Automated Unit & Integration Test Suite (tests/test_pack_forge.py)
# Author: Lee Klasinski | Copyright (c) 2026 Lee Klasinski. All Rights Reserved.
# Architecture: Fractal-State Architecture (U.S. Patent Pending, Provisional App. No. 64/213,742)

import os
import re
import sys
import pytest

# Relative path bridge: Point tests/ directly at ../backend so tests stay outside shipped server code.
BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, BACKEND_DIR)

from database import CatalogShelfRepository, initialize_database_hub  # type: ignore
from pack_engine import AccountVaultMinter, SixSlotProbabilityRoller, ValueFloorCheckValve  # type: ignore
from main import PackForgeFacade  # type: ignore


# Test Double (Stub): Deterministic dice tray that feeds exact pre-loaded floats with zero random drift.
class FixedQueueRNG:
    def __init__(self, random_queue=None):
        self.random_queue = list(random_queue or [0.50, 0.50])

    # Pop the next pre-loaded percentage float from the front of the test tray.
    def random(self):
        return self.random_queue.pop(0)

    # Always pick the first item on the coordinate shelf for 100% repeatable assertions.
    def choice(self, shelf):
        return shelf[0]

    # Always return k copies of the first coordinate on the shelf (Tier 1 or "0" hex character).
    def choices(self, shelf, weights=None, k=1):
        return [shelf[0] for _ in range(k)]

    # Always slice the first k unique items off the shelf in deterministic order.
    def sample(self, shelf, k=1):
        return list(shelf[:k])


# Isolated SQLite Sandbox Fixture: Spin up a fresh, disposable Series-1 database for each test in milliseconds.
@pytest.fixture
def sandbox_env(tmp_path):
    temp_db_path = os.path.join(str(tmp_path), "pytest_sandbox_forge.db")
    initialize_database_hub(temp_db_path).close()
    repo = CatalogShelfRepository(temp_db_path)
    return {
        "db_path": temp_db_path,
        "repo": repo,
        "shelves": repo.load_catalog_shelves(),
        "prices": repo.load_rarity_price_table(),
    }


# Unit Test 1: Verify increment_player_packs clamps negative qty inputs to +1 via the max(1, qty) check-valve.
def test_increment_player_packs_negative_qty_clamps_to_plus_one(sandbox_env):
    # Arrange: Load the sandbox repository where DEFAULT_PLAYER starts with 3 unopened packs
    repo = sandbox_env["repo"]

    # Act: Pass a negative purchase quantity (-5) into the check-valve spoke
    updated_state = repo.increment_player_packs("DEFAULT_PLAYER", qty=-5)

    # Assert: The max(1, qty) check-valve blocks the negative drain and adds +1 pack (3 -> 4)
    assert updated_state["available_packs"] == 4, "Negative qty must clamp to +1 so pack balance reaches 4."


# Unit Test 2 (Commit #7B Bug Regression): Verify chase-exclusive items never leak into Bucket-0 standard gear.
def test_get_standard_gear_map_chase_signature_gear_excluded_from_standard_pool(sandbox_env):
    # Arrange: Set up the probability roller and pull the seeded Series-1 catalog shelves
    roller = SixSlotProbabilityRoller(crypto_rng=FixedQueueRNG())
    shelves = sandbox_env["shelves"]

    # Act: Filter SERIES_GEAR into Bucket 0 (standard Tiers 1-6) using the max() chase check-valve
    standard_gear_map = roller.get_standard_gear_map(shelves)

    # Assert: Only the 8 non-chase gear items enter Bucket 0; signature GEAR-01 (Severance) stays isolated
    assert len(standard_gear_map) == 8, "Bucket 0 must hold exactly the 8 non-chase standard gear cards."
    assert "GEAR-01" not in standard_gear_map, "Chase weapon GEAR-01 (Severance) must never enter standard Tiers 1-6."
    assert "GEAR-03" in standard_gear_map, "Standard shield GEAR-03 must remain available in Bucket 0."


# Unit Test 3: Verify build_card_cartridge clamps Tier 0 and Tier 6 skill columns via max(0, rarity_tier - 1).
def test_build_card_cartridge_tier_zero_and_six_clamps_skill_columns_and_maps_price(sandbox_env):
    # Arrange: Grab a Tier 0 Store consumable (STORE-01) and a standard Gear card (GEAR-03)
    roller = SixSlotProbabilityRoller(crypto_rng=FixedQueueRNG())
    store_item = sandbox_env["shelves"]["STORE_ITEM"][0]
    gear_item = sandbox_env["shelves"]["SERIES_GEAR"][2]
    prices = sandbox_env["prices"]

    # Act: Stamp a Tier 0 Store cartridge and a Tier 6 Artifact Onyx Gear cartridge
    store_cartridge = roller.build_card_cartridge(5, store_item, 0, "NONE", prices)
    onyx_cartridge = roller.build_card_cartridge(6, gear_item, 6, "NONE", prices)

    # Assert: Tier 0 clamps cleanly to 0 columns ($4.99); Tier 6 unlocks 5 bonus columns ($12.00)
    assert store_cartridge["unlocked_skill_columns"] == 0, "Tier 0 Store items must clamp to 0 skill columns."
    assert store_cartridge["market_value"] == 4.99, "STORE-01 must map directly to its $4.99 shelf coordinate."
    assert onyx_cartridge["unlocked_skill_columns"] == 5, "Tier 6 Artifact Onyx gear must unlock 5 skill columns."
    assert onyx_cartridge["market_value"] == 12.00, "Tier 6 standard gear must map to the $12.00 price coordinate."


# Unit Test 4: Verify pull_forward_slots_one_to_four pulls 1 guaranteed Resource and 3 deduplicated Gear cards.
def test_pull_forward_slots_one_to_four_standard_shelves_returns_resource_and_three_unique_gear(sandbox_env):
    # Arrange: Wire the probability roller with our deterministic Fake Dice Rig
    roller = SixSlotProbabilityRoller(crypto_rng=FixedQueueRNG())

    # Act: Pull the forward 4 card slots from the Resource and Bucket-0 Series Gear shelves
    forward_cards = roller.pull_forward_slots_one_to_four(sandbox_env["shelves"], sandbox_env["prices"])
    gear_slot_ids = {card["card_id"] for card in forward_cards[1:]}

    # Assert: Slot 1 is a RESOURCE and Slots 2-4 hold 3 distinct SERIES_GEAR card IDs with zero duplicates
    assert len(forward_cards) == 4, "Forward spoke must output exactly 4 card cartridges."
    assert forward_cards[0]["pool_category"] == "RESOURCE", "Slot 1 must always pull from the RESOURCE shelf."
    assert len(gear_slot_ids) == 3, "Slots 2, 3, and 4 must contain 3 unique non-duplicate gear card IDs."


# Unit Test 5: Verify resolve_slot_five_reverse routes rolls below 0.20 to Row 1 (Tier 0 Store Item shelf).
def test_resolve_slot_five_reverse_roll_under_twenty_percent_routes_to_store_shelf(sandbox_env):
    # Arrange: Load 0.15 into the fake dice tray (inside the 20% Store gate) and pull Slots 1-4
    roller = SixSlotProbabilityRoller(crypto_rng=FixedQueueRNG(random_queue=[0.15]))
    shelves = sandbox_env["shelves"]
    prices = sandbox_env["prices"]
    forward_cards = roller.pull_forward_slots_one_to_four(shelves, prices)

    # Act: Resolve Slot 5 reverse gate using the integer coordinate index
    slot_five_card = roller.resolve_slot_five_reverse(shelves, prices, forward_cards)

    # Assert: Gate index 1 selects Row 1 (STORE_ITEM at fixed Tier 0)
    assert slot_five_card["pool_category"] == "STORE_ITEM", "A 0.15 roll (< 0.20) must route Slot 5 to STORE_ITEM."
    assert slot_five_card["rarity_tier"] == 0, "Store items pulled in Slot 5 must lock to Tier 0 (STORE_FIXED)."


# Unit Test 6: Verify resolve_slot_five_reverse routes rolls >= 0.20 to Rare Blue+ deduplicated gear.
def test_resolve_slot_five_reverse_roll_above_twenty_percent_clamps_rare_blue_unique_gear(sandbox_env):
    # Arrange: Load 0.85 into the fake dice tray (misses the 20% Store gate -> routes to Row 0 Gear)
    roller = SixSlotProbabilityRoller(crypto_rng=FixedQueueRNG(random_queue=[0.85]))
    shelves = sandbox_env["shelves"]
    prices = sandbox_env["prices"]
    forward_cards = roller.pull_forward_slots_one_to_four(shelves, prices)
    prior_card_ids = {card["card_id"] for card in forward_cards}

    # Act: Resolve Slot 5 reverse gate against remaining unpulled Bucket-0 gear
    slot_five_card = roller.resolve_slot_five_reverse(shelves, prices, forward_cards)

    # Assert: Gate index 0 selects unique SERIES_GEAR clamped at Rare Blue (Tier 3) or higher
    assert slot_five_card["pool_category"] == "SERIES_GEAR", "A 0.85 roll must route Slot 5 to SERIES_GEAR."
    assert slot_five_card["rarity_tier"] >= 3, "Slot 5 gear must clamp to Rare Blue (Tier 3) or higher."
    assert slot_five_card["card_id"] not in prior_card_ids, "Slot 5 gear must not duplicate Slots 2-4."


# Unit Test 7: Verify resolve_slot_six_reverse 1% Chase hit locks Tier 6 Variant and resets pity counter to 0.
def test_resolve_slot_six_reverse_one_percent_chase_hit_locks_tier_six_and_resets_pity(sandbox_env):
    # Arrange: Load 0.005 (< 0.01 Chase Gate) and 0.50 into the dice tray with player pity sitting at 7
    roller = SixSlotProbabilityRoller(crypto_rng=FixedQueueRNG(random_queue=[0.005, 0.50]))
    shelves = sandbox_env["shelves"]
    prices = sandbox_env["prices"]
    pack_so_far = roller.pull_forward_slots_one_to_four(shelves, prices)
    player_state = {"player_id": "DEFAULT_PLAYER", "available_packs": 3, "slot6_pity_counter": 7}

    # Act: Resolve Slot 6 priority check-valve max(chase*2, store)
    slot_six_card, next_pity = roller.resolve_slot_six_reverse(player_state, shelves, prices, pack_so_far)

    # Assert: Route index 2 locks Tier 6 FULL_ART/HOLOGRAM chase card and resets pity counter from 7 to 0
    assert slot_six_card["rarity_tier"] == 6, "Chase gate hit must lock Slot 6 to Tier 6 (ARTIFACT_ONYX)."
    assert slot_six_card["chase_variant"] in ("FULL_ART", "HOLOGRAM"), "Chase hit must carry FULL_ART or HOLOGRAM tag."
    assert next_pity == 0, "Pulling a Tier 6 Chase variant must reset slot6_pity_counter to 0."


# Unit Test 8: Verify resolve_slot_six_reverse Pack-10 Pity Cap (pity == 9) forces Tier 6 Onyx and resets pity.
def test_resolve_slot_six_reverse_pack_ten_pity_cap_forces_artifact_onyx_upgrade(sandbox_env):
    # Arrange: Miss both Chase (0.50) and Store (0.50) gates while player is on Pack 10 (pity counter == 9)
    roller = SixSlotProbabilityRoller(crypto_rng=FixedQueueRNG(random_queue=[0.50, 0.50]))
    shelves = sandbox_env["shelves"]
    prices = sandbox_env["prices"]
    pack_so_far = roller.pull_forward_slots_one_to_four(shelves, prices)
    player_state = {"player_id": "DEFAULT_PLAYER", "available_packs": 3, "slot6_pity_counter": 9}

    # Act: Resolve Slot 6 where natural roll is Tier 4 (Exotic Purple) but pity check-valve is at threshold 9
    slot_six_card, next_pity = roller.resolve_slot_six_reverse(player_state, shelves, prices, pack_so_far)

    # Assert: Pity check-valve max(natural_tier, pity_override_tier) clamps Tier 4 up to Tier 6 Onyx and resets pity
    assert slot_six_card["rarity_tier"] == 6, "Pack-10 pity cap (counter == 9) must override gear to Tier 6 Onyx."
    assert slot_six_card["rarity_label"] == "ARTIFACT_ONYX", "Pity-clamped gear must carry ARTIFACT_ONYX label."
    assert next_pity == 0, "Triggering Pack-10 Onyx pity must reset slot6_pity_counter back to 0."


# Unit Test 9: Verify ValueFloorCheckValve upgrades a $3.89 cold pack to >= $5.00 in one branchless pass.
def test_calculate_and_shift_pack_to_value_floor_cold_pack_upgrades_in_single_pass(sandbox_env):
    # Arrange: Build a synthetic $3.89 cold pack ($0.50 Resource + four $0.35 Tier-1 Gear + $1.99 Store item)
    roller = SixSlotProbabilityRoller(crypto_rng=FixedQueueRNG())
    check_valve = ValueFloorCheckValve(minimum_pack_floor=5.00)
    shelves = sandbox_env["shelves"]
    prices = sandbox_env["prices"]
    standard_gear = list(roller.get_standard_gear_map(shelves).values())
    cold_pack = [
        roller.build_card_cartridge(1, shelves["RESOURCE"][0], 2, "NONE", prices),
        roller.build_card_cartridge(2, standard_gear[0], 1, "NONE", prices),
        roller.build_card_cartridge(3, standard_gear[1], 1, "NONE", prices),
        roller.build_card_cartridge(4, standard_gear[2], 1, "NONE", prices),
        roller.build_card_cartridge(5, standard_gear[3], 1, "NONE", prices),
        roller.build_card_cartridge(6, shelves["STORE_ITEM"][2], 0, "NONE", prices),
    ]

    # Act: Measure the one-way check-valve deficit (+$1.11) and slide the highest eligible gear slot up the shelf
    deficit = check_valve.calculate_floor_deficit(cold_pack)
    shifted_pack = check_valve.shift_pack_to_value_floor(cold_pack, deficit, prices)
    shifted_total = round(sum(card["market_value"] for card in shifted_pack), 2)

    # Assert: Deficit is $1.11, Slot 5 gear shifts from Tier 1 ($0.35) to Tier 3 ($1.60), and pack hits $5.14
    assert deficit == 1.11, "A $3.89 cold pack must produce an exact $1.11 check-valve deficit below $5.00."
    assert shifted_pack[4]["rarity_tier"] == 3, "Highest eligible gear (Slot 5) must shift up to Tier 3 ($1.60)."
    assert shifted_total >= 5.00, "Shifted pack total ($5.14) must clear the $5.00 floor in a single pass."


# Unit Test 10: Verify generate_cpf_serial formats cryptographic serials matching CPF-[YYYYMMDD]-[TYPE]-T[TIER]-[HEX].
def test_generate_cpf_serial_minted_card_matches_cryptographic_hld_format(sandbox_env):
    # Arrange: Set up the vault minter with deterministic hex RNG and a Tier 4 SERIES_GEAR cartridge
    minter = AccountVaultMinter(db_path=sandbox_env["db_path"], hex_rng=FixedQueueRNG())
    sample_card = {"pool_category": "SERIES_GEAR", "rarity_tier": 4}

    # Act: Mint a CPF serial string for the gear cartridge
    serial_number = minter.generate_cpf_serial(sample_card)

    # Assert: Serial matches exact HLD contract CPF-[8-digit UTC date]-GEAR-T4-[6 uppercase hex chars]
    assert re.match(r"^CPF-\d{8}-GEAR-T4-[0-9A-F]{6}$", serial_number) is not None, "Serial must match CPF-YYYYMMDD-GEAR-T4-XXXXXX."


# Integration Test 11 (Commit #6 Bug Regression): Verify PackForgeFacade converts URL string qty to int and saves to SQLite.
def test_purchase_pack_credits_string_query_qty_converts_to_int_and_commits_to_sqlite(sandbox_env):
    # Arrange: Spin up the full PackForgeFacade hub wired to the isolated SQLite sandbox database
    facade = PackForgeFacade(db_path=sandbox_env["db_path"])

    # Act: Pass raw string qty="2" (matching a browser URL query-string parameter) through the Facade hub
    purchase_response = facade.purchase_pack_credits(player_id="DEFAULT_PLAYER", qty="2")

    # Assert: Facade converts string "2" to int 2 and saves the new balance (3 + 2 = 5) in SQLite
    assert purchase_response["status"] == "PACK_PURCHASE_CONFIRMED", "Purchase hub must confirm transaction."
    assert purchase_response["packs_added"] == 2, "URL query string qty='2' must convert cleanly to int 2."
    assert purchase_response["available_packs"] == 5, "SQLite player_state must increment from 3 to 5 packs."


# Integration Test 12: Verify end-to-end PackForgeFacade pipeline opens 3 packs, mints 18 vault cards, and blocks at 0.
def test_open_booster_pack_hub_full_pipeline_mints_vault_and_blocks_zero_balance(sandbox_env):
    # Arrange: Spin up the full PackForgeFacade hub where DEFAULT_PLAYER starts with 3 available packs
    facade = PackForgeFacade(db_path=sandbox_env["db_path"])

    # Act: Open all 3 starting packs end-to-end, attempt a 4th open at 0 credits, and query the SQLite vault ledger
    opened_batches = [facade.open_booster_pack_hub("DEFAULT_PLAYER") for _ in range(3)]
    empty_guard_response = facade.open_booster_pack_hub("DEFAULT_PLAYER")
    vault_ledger = facade.fetch_player_vault("DEFAULT_PLAYER")

    # Assert: All 3 packs clear the $5.00 floor, 18 CPF cards persist in SQLite, and the 4th call returns NO_PACKS_AVAILABLE
    assert all(batch["final_pack_value"] >= 5.00 for batch in opened_batches), "Every minted pack must clear $5.00."
    assert empty_guard_response["status"] == "NO_PACKS_AVAILABLE", "4th open at 0 packs must hit empty dispatch shelf."
    assert vault_ledger["total_minted_cards"] == 18, "3 opened packs must persist 18 CPF rows in account_vault."


if __name__ == "__main__":
    raise SystemExit(pytest.main(["-v", "--tb=short", "-W", "ignore", __file__]))