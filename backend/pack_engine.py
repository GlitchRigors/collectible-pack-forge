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

# Slot 6 coordinate shelves: Row 0 = Exotic Purple+ Gear (Tiers 4-6); Row 1 = 10% Store; Row 2 = 1% Chase
SLOT_SIX_CHASE_GATE = 0.01
SLOT_SIX_STORE_GATE = 0.10
SLOT_SIX_TIER_SHELF = (4, 5, 6)
SLOT_SIX_WEIGHT_SHELF = (65, 25, 10)
CHASE_VARIANT_WEIGHTS = (80, 20)
CHASE_FIXED_TIER = 6
PITY_CAP_THRESHOLD = 9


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
        natural_gear_tier = self.crypto_rng.choices(SLOT_SIX_TIER_SHELF, weights=SLOT_SIX_WEIGHT_SHELF, k=1)[0]
        pity_override_tier = CHASE_FIXED_TIER * int(current_pity >= PITY_CAP_THRESHOLD)
        clamped_gear_tier = max(natural_gear_tier, pity_override_tier)
        gear_candidate = (self.crypto_rng.choice(available_gear_shelf), clamped_gear_tier, "NONE")

        # Stage 4: Priority check-valve max(chase*2, store) selects Row 2, Row 1, or Row 0 and updates pity
        slot_six_routes = (gear_candidate, store_candidate, chase_candidate)
        hit_chase_gate = int(self.crypto_rng.random() < SLOT_SIX_CHASE_GATE)
        hit_store_gate = int(self.crypto_rng.random() < SLOT_SIX_STORE_GATE)
        route_index = max(hit_chase_gate * 2, hit_store_gate)

        picked_item, picked_tier, picked_variant = slot_six_routes[route_index]
        keep_building_pity = int((route_index == 0) and (picked_tier < CHASE_FIXED_TIER))
        next_pity_counter = (current_pity + 1) * keep_building_pity
        slot_six_card = self.build_card_cartridge(6, picked_item, picked_tier, picked_variant, prices)
        return slot_six_card, next_pity_counter


# Local T4 + T5 + T6 Verification Spoke: Stress-test 500 full 6-card packs and Pack-10 pity clamp.
def verify_t6_slot_six_spoke():
    from database import CatalogShelfRepository, initialize_database_hub

    initialize_database_hub().close()
    shelf_repo = CatalogShelfRepository()
    shelves = shelf_repo.load_catalog_shelves()
    prices = shelf_repo.load_rarity_price_table()

    roller = SixSlotProbabilityRoller()
    gear_buckets = (set(), set())
    for item in shelves["SERIES_GEAR"]:
        gear_buckets[max(item["has_full_art"], item["has_hologram"])].add(item["card_id"])
    standard_ids = gear_buckets[0]

    sim_state = {"player_id": "DEFAULT_PLAYER", "slot6_pity_counter": 0}
    chase_hits = 0
    store_hits = 0
    low_tier_leaks = 0
    duplicate_leaks = 0
    pity_overflow_leaks = 0
    sample_pack = []

    for _ in range(500):
        pack = roller.pull_forward_slots_one_to_four(shelves, prices)
        pack.append(roller.resolve_slot_five_reverse(shelves, prices, pack))
        slot_six_card, next_pity = roller.resolve_slot_six_reverse(sim_state, shelves, prices, pack)
        pack.append(slot_six_card)
        sim_state["slot6_pity_counter"] = next_pity
        sample_pack = pack

        is_chase = slot_six_card["chase_variant"] != "NONE"
        is_store = slot_six_card["pool_category"] == "STORE_ITEM"
        is_standard_gear = (not is_chase) and (not is_store)

        chase_hits += int(is_chase)
        store_hits += int(is_store)
        low_tier_leaks += int(is_standard_gear and (slot_six_card["rarity_tier"] < 4))
        pity_overflow_leaks += int(next_pity > PITY_CAP_THRESHOLD)

        pulled_standard_buckets = ([], [])
        for card in pack:
            pulled_standard_buckets[int(card["card_id"] in standard_ids)].append(card["card_id"])
        pulled_standard_gear = pulled_standard_buckets[1]
        duplicate_leaks += int(len(pulled_standard_gear) != len(set(pulled_standard_gear)))

    pack_ten_leaks = 0
    for _ in range(25):
        pity_nine_state = {"player_id": "DEFAULT_PLAYER", "slot6_pity_counter": 9}
        base_five = roller.pull_forward_slots_one_to_four(shelves, prices)
        base_five.append(roller.resolve_slot_five_reverse(shelves, prices, base_five))
        pity_card, reset_pity = roller.resolve_slot_six_reverse(pity_nine_state, shelves, prices, base_five)
        valid_pack_ten = (pity_card["rarity_tier"] == 6) or (pity_card["pool_category"] == "STORE_ITEM")
        pack_ten_leaks += int((not valid_pack_ten) or (reset_pity != 0))

    print(
        f"T6 Zero-Branch FSP Verification (500 Packs) -> Chase Hits: {chase_hits} | Store Hits: {store_hits} | "
        f"Below-Purple Leaks: {low_tier_leaks} | Duplicate Leaks: {duplicate_leaks} | "
        f"Pity Overflows: {pity_overflow_leaks} | Pack-10 Pity Leaks: {pack_ten_leaks}"
    )
    for card in sample_pack:
        print(
            f"  Slot {card['slot_number']}: {card['card_id']} ({card['item_name']}) | "
            f"Tier {card['rarity_tier']} {card['rarity_label']} [{card['chase_variant']}] | "
            f"Skill Cols: {card['unlocked_skill_columns']} | ${card['market_value']:.2f}"
        )


if __name__ == "__main__":
    verify_t6_slot_six_spoke()