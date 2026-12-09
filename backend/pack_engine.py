# Collectible Pack Forge - 6-Slot Probability, Floor Check-Valve & Minting Engine (backend/pack_engine.py)
# Author: Lee Klasinski | Copyright (c) 2026 Lee Klasinski. All Rights Reserved.
# Architecture: Fractal-State Architecture (U.S. Patent Pending, Provisional App. No. 64/213,742)

import secrets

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


# Local T4 + T5 Verification Spoke: Stress-test 100 runs with zero conditional branching.
def verify_t5_slot_five_spoke():
    from database import CatalogShelfRepository, initialize_database_hub

    initialize_database_hub().close()
    shelf_repo = CatalogShelfRepository()
    shelves = shelf_repo.load_catalog_shelves()
    prices = shelf_repo.load_rarity_price_table()

    roller = SixSlotProbabilityRoller()
    gear_buckets = (set(), set())
    for item in shelves["SERIES_GEAR"]:
        gear_buckets[max(item["has_full_art"], item["has_hologram"])].add(item["card_id"])
    chase_ids = gear_buckets[1]

    store_hits = 0
    low_tier_leaks = 0
    duplicate_leaks = 0
    chase_leaks = 0
    sample_pack = []

    for _ in range(100):
        pack = roller.pull_forward_slots_one_to_four(shelves, prices)
        slot_five_card = roller.resolve_slot_five_reverse(shelves, prices, pack)
        pack.append(slot_five_card)
        sample_pack = pack

        is_store = slot_five_card["pool_category"] == "STORE_ITEM"
        store_hits += int(is_store)
        low_tier_leaks += int((not is_store) and (slot_five_card["rarity_tier"] < 3))

        category_buckets = ([], [])
        for card in pack:
            category_buckets[int(card["pool_category"] == "SERIES_GEAR")].append(card["card_id"])
        gear_ids = category_buckets[1]

        duplicate_leaks += int(len(gear_ids) != len(set(gear_ids)))
        chase_leaks += int(len(set(gear_ids) & chase_ids) > 0)

    print(
        f"T5 Zero-Branch FSP Verification (100 Runs) -> Store Hits: {store_hits}/100 | "
        f"White/Green Leaks: {low_tier_leaks} | Duplicate Leaks: {duplicate_leaks} | Chase Leaks: {chase_leaks}"
    )
    for card in sample_pack:
        print(
            f"  Slot {card['slot_number']}: {card['card_id']} ({card['item_name']}) | "
            f"Tier {card['rarity_tier']} {card['rarity_label']} | "
            f"Skill Cols: {card['unlocked_skill_columns']} | ${card['market_value']:.2f}"
        )


if __name__ == "__main__":
    verify_t5_slot_five_spoke()