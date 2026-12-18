# Collectible Pack Forge - 6-Slot Probability, Floor Check-Valve & Minting Engine (backend/pack_engine.py)
# Author: Lee Klasinski | Copyright (c) 2026 Lee Klasinski. All Rights Reserved.
# Architecture: Fractal-State Architecture (U.S. Patent Pending, Provisional App. No. 64/213,742)

from datetime import datetime, timezone
import os
import secrets
import tempfile
from database import DB_FILE_PATH, open_sqlite_connection

# Pre-sorted coordinate shelves for Rarity Tiers 0-6 (zero if/elif/else rarity trees)
RARITY_TIER_LABELS = {
    0: "STORE_FIXED",
    1: "COMMON_WHITE",
    2: "UNCOMMON_GREEN",
    3: "RARE_BLUE",
    4: "EXOTIC_PURPLE",
    5: "LEGENDARY_GOLD",
    6: "ARTIFACT_ONYX",
}
FORWARD_TIER_SHELF = (1, 2, 3, 4, 5, 6)
FORWARD_WEIGHT_SHELF = (45, 25, 15, 8, 5, 2)

# Slot 5 coordinate shelves: Row 0 pulls Rare Blue+ gear (Tiers 3-6); Row 1 pulls Tier 0 Store Items
SLOT_FIVE_STORE_GATE = 0.20
SLOT_FIVE_TIER_SHELF = (3, 4, 5, 6)
SLOT_FIVE_WEIGHT_SHELF = (55, 28, 12, 5)
STORE_FIXED_TIER_SHELF = (0,)
STORE_FIXED_WEIGHT_SHELF = (100,)

# Slot 6 coordinate shelves: Row 0 = Exotic Purple+ Gear (Tiers 4-6); Row 1 = 10% Store; Row 2 = 1% Chase
SLOT_SIX_CHASE_GATE = 0.01
SLOT_SIX_STORE_GATE = 0.10
SLOT_SIX_TIER_SHELF = (4, 5, 6)
SLOT_SIX_WEIGHT_SHELF = (65, 25, 10)
CHASE_VARIANT_WEIGHTS = (80, 20)
CHASE_FIXED_TIER = 6
PITY_CAP_THRESHOLD = 9

# CPF serial minting coordinate shelves
SERIAL_TYPE_SHELF = {
    "RESOURCE": "RESC",
    "SERIES_GEAR": "GEAR",
    "CHASE_CHARACTER": "CHAS",
    "STORE_ITEM": "STOR",
}
HEX_ALPHABET = "0123456789ABCDEF"


# UML Probability Spoke Class: Resolves Slots 1-6 using pure coordinate shelves, set math, and check-valves.
class SixSlotProbabilityRoller:
    def __init__(self, crypto_rng=None):
        # Allow pytest to inject a seeded RNG through the front door; default to cryptographic OS randomness
        self.crypto_rng = crypto_rng or secrets.SystemRandom()

    # Route Series Gear into Bucket 0 (Standard Tiers 1-6) or Bucket 1 (Chase-Only) via max() check-valve.
    def get_standard_gear_map(self, shelves):
        gear_buckets = ({}, {})
        for item in shelves["SERIES_GEAR"]:
            chase_flag = max(item["has_full_art"], item["has_hologram"])
            gear_buckets[chase_flag][item["card_id"]] = item
        return gear_buckets[0]

    # Sort chase-eligible gear and anthology characters onto FULL_ART (80%) and HOLOGRAM (20%) shelves.
    def get_chase_variant_shelves(self, shelves):
        full_art_buckets = ([], [])
        hologram_buckets = ([], [])
        for item in shelves["SERIES_GEAR"] + shelves["CHASE_CHARACTER"]:
            full_art_buckets[item["has_full_art"]].append(item)
            hologram_buckets[item["has_hologram"]].append(item)
        return (
            (full_art_buckets[1], "FULL_ART"),
            (hologram_buckets[1], "HOLOGRAM"),
        )

    # Stamp a single rolled card into a clean data cartridge with clamped skill columns and shelf price.
    def build_card_cartridge(self, slot_number, item_record, rarity_tier, chase_variant, prices):
        card_id = item_record["card_id"]

        # One-way floor check-valve: Tier 0 Store items and Tier 1 Commons both clamp to 0 bonus skill columns
        unlocked_columns = max(0, rarity_tier - 1)
        market_value = prices[(card_id, rarity_tier, chase_variant)]

        return {
            "slot_number": slot_number,
            "card_id": card_id,
            "item_name": item_record["item_name"],
            "pool_category": item_record["pool_category"],
            "gear_subtype": item_record["gear_subtype"],
            "rarity_tier": rarity_tier,
            "rarity_label": RARITY_TIER_LABELS[rarity_tier],
            "chase_variant": chase_variant,
            "innate_trait_count": item_record["innate_trait_count"],
            "unlocked_skill_columns": unlocked_columns,
            "market_value": market_value,
            "image_key": item_record["image_key"],
        }

    # T4 Forward Roll Spoke: Pull 1 guaranteed Resource (Slot 1) and 3 unique standard Gear cards (Slots 2-4).
    def pull_forward_slots_one_to_four(self, shelves, prices):
        # Stage 1: Slot 1 always pulls from the Resource shelf (Chunk, Case, or Crate) across Tiers 1-6
        resource_item = self.crypto_rng.choice(shelves["RESOURCE"])
        slot_one_tier = self.crypto_rng.choices(FORWARD_TIER_SHELF, weights=FORWARD_WEIGHT_SHELF, k=1)[0]
        pack_cards = [
            self.build_card_cartridge(1, resource_item, slot_one_tier, "NONE", prices)
        ]

        # Stage 2: Sample 3 distinct Bucket-0 standard Gear items in one pass (zero while-loops or if-branches)
        standard_gear_shelf = list(self.get_standard_gear_map(shelves).values())
        unique_gear_items = self.crypto_rng.sample(standard_gear_shelf, k=3)
        for slot_number, gear_item in enumerate(unique_gear_items, start=2):
            gear_tier = self.crypto_rng.choices(FORWARD_TIER_SHELF, weights=FORWARD_WEIGHT_SHELF, k=1)[0]
            pack_cards.append(
                self.build_card_cartridge(slot_number, gear_item, gear_tier, "NONE", prices)
            )

        return pack_cards

    # T5 Zero-Branch Reverse Spoke: Index Row 1 on a 20% Store hit, or Row 0 for Rare Blue+ deduplicated gear.
    def resolve_slot_five_reverse(self, shelves, prices, pack):
        # Stage 1: Subtract already-pulled card IDs from Bucket-0 standard gear via pure set difference
        standard_gear_map = self.get_standard_gear_map(shelves)
        used_card_ids = {card["card_id"] for card in pack}
        remaining_gear_ids = sorted(standard_gear_map.keys() - used_card_ids)
        available_gear_shelf = [standard_gear_map[card_id] for card_id in remaining_gear_ids]

        # Stage 2: Build the 2-row Slot 5 route coordinate shelf (Row 0 = Rare Blue+ Gear, Row 1 = Tier 0 Store)
        slot_five_routes = (
            (available_gear_shelf, SLOT_FIVE_TIER_SHELF, SLOT_FIVE_WEIGHT_SHELF),
            (shelves["STORE_ITEM"], STORE_FIXED_TIER_SHELF, STORE_FIXED_WEIGHT_SHELF),
        )

        # Stage 3: Integer gate coordinate (0 or 1) selects the active shelf row in one pass with zero if/else
        gate_index = int(self.crypto_rng.random() < SLOT_FIVE_STORE_GATE)
        item_shelf, tier_shelf, weight_shelf = slot_five_routes[gate_index]
        picked_item = self.crypto_rng.choice(item_shelf)
        picked_tier = self.crypto_rng.choices(tier_shelf, weights=weight_shelf, k=1)[0]
        return self.build_card_cartridge(5, picked_item, picked_tier, "NONE", prices)

    # T6 Zero-Branch Reverse Spoke: Resolve 1% Chase (80/20 FA/Holo), 10% Store, Exotic+ Gear, and Pack-10 Pity.
    def resolve_slot_six_reverse(self, player_state, shelves, prices, pack):
        # Stage 1: Prepare Gate 1 Chase candidate (80% FULL_ART / 20% HOLOGRAM locked at Tier 6 Onyx)
        chase_shelves = self.get_chase_variant_shelves(shelves)
        chase_shelf, chase_variant_tag = self.crypto_rng.choices(
            chase_shelves, weights=CHASE_VARIANT_WEIGHTS, k=1
        )[0]
        chase_candidate = (self.crypto_rng.choice(chase_shelf), CHASE_FIXED_TIER, chase_variant_tag)

        # Stage 2: Prepare Gate 2 stackable Store candidate (fixed USD price at Tier 0)
        store_candidate = (self.crypto_rng.choice(shelves["STORE_ITEM"]), 0, "NONE")

        # Stage 3: Prepare Gate 3 unique Exotic Purple+ Gear candidate with Pack-10 Onyx pity check-valve
        standard_gear_map = self.get_standard_gear_map(shelves)
        used_card_ids = {card["card_id"] for card in pack}
        remaining_gear_ids = sorted(standard_gear_map.keys() - used_card_ids)
        available_gear_shelf = [standard_gear_map[card_id] for card_id in remaining_gear_ids]

        current_pity = player_state["slot6_pity_counter"]
        pity_triggered = int(current_pity >= PITY_CAP_THRESHOLD)
        natural_gear_tier = self.crypto_rng.choices(SLOT_SIX_TIER_SHELF, weights=SLOT_SIX_WEIGHT_SHELF, k=1)[0]
        pity_override_tier = CHASE_FIXED_TIER * pity_triggered
        clamped_gear_tier = max(natural_gear_tier, pity_override_tier)
        gear_candidate = (self.crypto_rng.choice(available_gear_shelf), clamped_gear_tier, "NONE")

        # Stage 4: Shut Store Row 1 on Pack-10 pity and only reset pity when an actual Tier 6 card drops
        slot_six_routes = (gear_candidate, store_candidate, chase_candidate)
        hit_chase_gate = int(self.crypto_rng.random() < SLOT_SIX_CHASE_GATE)
        hit_store_gate = int(self.crypto_rng.random() < SLOT_SIX_STORE_GATE) * (1 - pity_triggered)
        route_index = max(hit_chase_gate * 2, hit_store_gate)

        picked_item, picked_tier, picked_variant = slot_six_routes[route_index]
        keep_building_pity = int(picked_tier < CHASE_FIXED_TIER)
        next_pity_counter = (current_pity + 1) * keep_building_pity
        slot_six_card = self.build_card_cartridge(6, picked_item, picked_tier, picked_variant, prices)
        return slot_six_card, next_pity_counter


# UML Check-Valve Spoke Class: Enforces the $5.00 minimum pack value floor in one branchless pass.
class ValueFloorCheckValve:
    def __init__(self, minimum_pack_floor=5.00):
        self.minimum_pack_floor = minimum_pack_floor

    # One-way floor check-valve: stay shut at 0.0 when natural pack value already clears $5.00.
    def calculate_floor_deficit(self, pack_cards):
        current_total = round(sum(card["market_value"] for card in pack_cards), 2)
        return round(max(0.0, self.minimum_pack_floor - current_total), 2)

    # Slide the highest eligible non-store gear slot up the price coordinate shelf in one pass.
    def shift_pack_to_value_floor(self, pack_cards, deficit, prices):
        # Stage 1: Clone card cartridges and locate the highest standard gear slot index
        updated_cards = [dict(card) for card in pack_cards]
        eligible_buckets = ([], [])
        for index, card in enumerate(updated_cards):
            is_upgradeable = int(
                (card["pool_category"] == "SERIES_GEAR") and (card["chase_variant"] == "NONE")
            )
            eligible_buckets[is_upgradeable].append(index)

        target_index = ([0] + eligible_buckets[1])[-1]
        target_card = updated_cards[target_index]
        card_id = target_card["card_id"]

        # Stage 2: Clamp target price to the Tier 6 ceiling and count shelf steps below target
        max_card_price = prices[(card_id, 6, "NONE")]
        required_price = min(max_card_price, round(target_card["market_value"] + deficit, 2))
        tiers_below_target = sum(
            int(prices[(card_id, tier, "NONE")] < required_price)
            for tier in FORWARD_TIER_SHELF
        )

        # Stage 3: Stamp upgraded tier, skill columns, and shelf value (stays unchanged when deficit is 0.0)
        upgraded_tier = max(target_card["rarity_tier"], tiers_below_target + 1)
        target_card["rarity_tier"] = upgraded_tier
        target_card["rarity_label"] = RARITY_TIER_LABELS[upgraded_tier]
        target_card["unlocked_skill_columns"] = max(0, upgraded_tier - 1)
        target_card["market_value"] = prices[(card_id, upgraded_tier, "NONE")]
        return updated_cards


# UML Minting Spoke Class: Stamps CPF cryptographic serials and commits packs atomically to SQLite.
class AccountVaultMinter:
    def __init__(self, db_path=DB_FILE_PATH, hex_rng=None):
        self.db_path = db_path
        self.hex_rng = hex_rng or secrets.SystemRandom()

    # Format unique serial numbers matching HLD contract: CPF-[YYYYMMDD]-[TYPE]-[TIER]-[HEX-ID].
    def generate_cpf_serial(self, card):
        utc_date = datetime.now(timezone.utc).strftime("%Y%m%d")
        type_code = SERIAL_TYPE_SHELF[card["pool_category"]]
        tier_code = f"T{card['rarity_tier']}"
        hex_id = "".join(self.hex_rng.choices(HEX_ALPHABET, k=6))
        return f"CPF-{utc_date}-{type_code}-{tier_code}-{hex_id}"

    # Decrement pack count, update Slot 6 pity, and commit all 6 CPF cards in one atomic SQLite transaction.
    def mint_pack_to_account_vault(self, player_id, pack_cards, final_pity_counter):
        # Stage 1: Stamp shared batch ID, UTC timestamp, and unique CPF serial onto each card cartridge
        utc_now = datetime.now(timezone.utc)
        batch_hex = "".join(self.hex_rng.choices(HEX_ALPHABET, k=6))
        pack_batch_id = f"BATCH-{utc_now.strftime('%Y%m%d')}-{batch_hex}"
        minted_at_utc = utc_now.strftime("%Y-%m-%dT%H:%M:%SZ")

        minted_cards = []
        vault_rows = []
        for card in pack_cards:
            minted_card = dict(card)
            serial_number = self.generate_cpf_serial(minted_card)
            minted_card["serial_number"] = serial_number
            minted_card["pack_batch_id"] = pack_batch_id
            minted_card["minted_at_utc"] = minted_at_utc
            minted_cards.append(minted_card)
            vault_rows.append((
                serial_number,
                player_id,
                pack_batch_id,
                minted_card["card_id"],
                minted_card["rarity_tier"],
                minted_card["chase_variant"],
                minted_card["unlocked_skill_columns"],
                minted_card["market_value"],
                minted_at_utc,
            ))

        # Stage 2: Commit player state update and all 6 vault rows inside a single ACID transaction
        with open_sqlite_connection(self.db_path) as db_connection:
            db_connection.execute(
                """
                UPDATE player_state
                SET available_packs = MAX(0, available_packs - 1),
                    slot6_pity_counter = ?
                WHERE player_id = ?;
                """,
                (final_pity_counter, player_id),
            )
            db_connection.executemany(
                "INSERT INTO account_vault VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);",
                vault_rows,
            )
            db_connection.commit()

        return minted_cards


# Local T7 Verification Spoke: Verify $3.89 cold-pack floor upgrade and atomic CPF SQLite minting.
def verify_t7_floor_and_minter():
    from database import CatalogShelfRepository, initialize_database_hub

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_db = os.path.join(temp_dir, "test_pack_forge.db")
        initialize_database_hub(temp_db).close()

        repo = CatalogShelfRepository(temp_db)
        shelves = repo.load_catalog_shelves()
        prices = repo.load_rarity_price_table()
        roller = SixSlotProbabilityRoller()
        check_valve = ValueFloorCheckValve(minimum_pack_floor=5.00)
        minter = AccountVaultMinter(db_path=temp_db)

        # Test 1: Feed a synthetic $3.89 cold roll into the check-valve to verify single-pass $5.00 floor clamping
        standard_gear = list(roller.get_standard_gear_map(shelves).values())
        cold_pack = [
            roller.build_card_cartridge(1, shelves["RESOURCE"][0], 2, "NONE", prices),
            roller.build_card_cartridge(2, standard_gear[0], 1, "NONE", prices),
            roller.build_card_cartridge(3, standard_gear[1], 1, "NONE", prices),
            roller.build_card_cartridge(4, standard_gear[2], 1, "NONE", prices),
            roller.build_card_cartridge(5, standard_gear[3], 1, "NONE", prices),
            roller.build_card_cartridge(6, shelves["STORE_ITEM"][2], 0, "NONE", prices),
        ]
        cold_sum = round(sum(c["market_value"] for c in cold_pack), 2)
        deficit = check_valve.calculate_floor_deficit(cold_pack)
        shifted_pack = check_valve.shift_pack_to_value_floor(cold_pack, deficit, prices)
        shifted_sum = round(sum(c["market_value"] for c in shifted_pack), 2)

        # Test 2: Run 200 live packs through check-valve and mint 1 live pack to temp SQLite vault
        under_floor_leaks = 0
        minted_sample = []
        for _ in range(200):
            state = repo.get_player_state("DEFAULT_PLAYER")
            pack = roller.pull_forward_slots_one_to_four(shelves, prices)
            pack.append(roller.resolve_slot_five_reverse(shelves, prices, pack))
            slot_six, next_pity = roller.resolve_slot_six_reverse(state, shelves, prices, pack)
            pack.append(slot_six)
            pack_deficit = check_valve.calculate_floor_deficit(pack)
            final_pack = check_valve.shift_pack_to_value_floor(pack, pack_deficit, prices)
            under_floor_leaks += int(round(sum(c["market_value"] for c in final_pack), 2) < 5.00)

        live_state = repo.get_player_state("DEFAULT_PLAYER")
        live_pack = roller.pull_forward_slots_one_to_four(shelves, prices)
        live_pack.append(roller.resolve_slot_five_reverse(shelves, prices, live_pack))
        live_six, live_pity = roller.resolve_slot_six_reverse(live_state, shelves, prices, live_pack)
        live_pack.append(live_six)
        live_deficit = check_valve.calculate_floor_deficit(live_pack)
        live_final = check_valve.shift_pack_to_value_floor(live_pack, live_deficit, prices)
        minted_sample = minter.mint_pack_to_account_vault("DEFAULT_PLAYER", live_final, live_pity)

        after_state = repo.get_player_state("DEFAULT_PLAYER")
        vault_records = repo.load_account_vault("DEFAULT_PLAYER")

        print(
            f"T7 Check-Valve Proof -> Cold Pack: ${cold_sum:.2f} | Deficit: +${deficit:.2f} | "
            f"Shifted Total: ${shifted_sum:.2f} | 200-Pack Under-$5 Leaks: {under_floor_leaks}"
        )
        print(
            f"T7 Atomic Minter Proof -> Packs Left: {after_state['available_packs']} (from 3) | "
            f"Vault Rows Saved: {len(vault_records)} | Batch: {minted_sample[0]['pack_batch_id']}"
        )
        for card in minted_sample:
            print(
                f"  Slot {card['slot_number']}: {card['serial_number']} | {card['item_name']} | "
                f"Tier {card['rarity_tier']} {card['rarity_label']} | ${card['market_value']:.2f}"
            )


if __name__ == "__main__":
    verify_t7_floor_and_minter()