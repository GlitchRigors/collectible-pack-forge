# Collectible Pack Forge - 6-Slot Probability, Floor Check-Valve & Minting Engine (backend/pack_engine.py)
# Author: Lee Klasinski | Copyright (c) 2026 Lee Klasinski. All Rights Reserved.

import secrets

# Pre-sorted coordinate shelves for Rarity Tiers 0-6 (eliminates nested if/else rarity trees)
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


# UML Probability Spoke Class: Resolves Slots 1-4 forward rolls and Slots 5-6 reverse gates.
class SixSlotProbabilityRoller:
    def __init__(self, crypto_rng=None):
        # Allow pytest to inject a seeded RNG through the front door; default to cryptographic OS randomness
        self.crypto_rng = crypto_rng if crypto_rng is not None else secrets.SystemRandom()

    # Keep signature Full-Art and Hologram chase gear out of standard Tiers 1-6 gear pulls.
    def get_standard_gear_shelf(self, shelves):
        return [
            item for item in shelves["SERIES_GEAR"]
            if item["has_full_art"] == 0 and item["has_hologram"] == 0
        ]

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

        # Stage 2: Sample 3 distinct non-chase Series Gear items in one pass (zero while-loops or chase leaks)
        standard_gear_shelf = self.get_standard_gear_shelf(shelves)
        unique_gear_items = self.crypto_rng.sample(standard_gear_shelf, k=3)
        for slot_number, gear_item in enumerate(unique_gear_items, start=2):
            gear_tier = self.crypto_rng.choices(FORWARD_TIER_SHELF, weights=FORWARD_WEIGHT_SHELF, k=1)[0]
            pack_cards.append(
                self.build_card_cartridge(slot_number, gear_item, gear_tier, "NONE", prices)
            )

        return pack_cards


# Local T4 Verification Spoke: Prove Slot 1 pulls a Resource, Slots 2-4 pull 3 unique standard Gear IDs,
# and signature Chase items (like Severance) never leak into normal rolls across 50 test runs.
def verify_t4_forward_spoke():
    from database import CatalogShelfRepository, initialize_database_hub

    initialize_database_hub().close()
    shelf_repo = CatalogShelfRepository()
    shelves = shelf_repo.load_catalog_shelves()
    prices = shelf_repo.load_rarity_price_table()

    roller = SixSlotProbabilityRoller()
    chase_ids = {
        item["card_id"] for item in shelves["SERIES_GEAR"]
        if item["has_full_art"] == 1 or item["has_hologram"] == 1
    }
    chase_leak_count = 0
    for _ in range(50):
        sample_pull = roller.pull_forward_slots_one_to_four(shelves, prices)
        if any(card["card_id"] in chase_ids for card in sample_pull):
            chase_leak_count += 1

    slots_one_to_four = roller.pull_forward_slots_one_to_four(shelves, prices)
    gear_ids = [card["card_id"] for card in slots_one_to_four[1:]]

    print(
        f"T4B Verification -> Slot 1 Category: {slots_one_to_four[0]['pool_category']} | "
        f"Unique Gear: {len(set(gear_ids))}/3 | Chase Leaks Across 50 Runs: {chase_leak_count}"
    )
    for card in slots_one_to_four:
        print(
            f"  Slot {card['slot_number']}: {card['card_id']} ({card['item_name']}) | "
            f"Tier {card['rarity_tier']} {card['rarity_label']} | "
            f"Skill Cols: {card['unlocked_skill_columns']} | ${card['market_value']:.2f}"
        )


if __name__ == "__main__":
    verify_t4_forward_spoke()