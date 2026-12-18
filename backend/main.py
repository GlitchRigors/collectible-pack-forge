# Collectible Pack Forge - FastAPI Server & PackForgeFacade Hub (backend/main.py)
# Author: Lee Klasinski | Copyright (c) 2026 Lee Klasinski. All Rights Reserved.
# Architecture: Fractal-State Architecture (U.S. Patent Pending, Provisional App. No. 64/213,742)

import os
import tempfile
from typing import Optional
from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
from database import DB_FILE_PATH, CatalogShelfRepository, initialize_database_hub
from pack_engine import AccountVaultMinter, SixSlotProbabilityRoller, ValueFloorCheckValve

# Point /static and index.html to backend/static via relative paths so local runs and Render match
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
INDEX_HTML_PATH = os.path.join(STATIC_DIR, "index.html")


# Master Hub Facade: Coordinates SQLite catalog shelves, 6-slot rolls, $5.00 check-valve, and CPF vault minting.
class PackForgeFacade:
    def __init__(self, db_path=DB_FILE_PATH):
        # Step 1: Ensure the 4 SQLite tables and 21 Series-1 items exist on cold start
        initialize_database_hub(db_path).close()

        # Step 2: Wire the 4 isolated spoke engines and lock the $5.00 pack value floor target
        self.catalog_repo = CatalogShelfRepository(db_path)
        self.probability_roller = SixSlotProbabilityRoller()
        self.floor_check_valve = ValueFloorCheckValve(minimum_pack_floor=5.00)
        self.vault_minter = AccountVaultMinter(db_path=db_path)
        self.default_floor_target = 5.00

    # Spoke 1: Assemble the Series-1 catalog shelves, rarity price list, and player pack count.
    def fetch_public_catalog(self, player_id="DEFAULT_PLAYER"):
        catalog_shelves = self.catalog_repo.load_catalog_shelves()
        raw_price_table = self.catalog_repo.load_rarity_price_table()
        player_state = self.catalog_repo.get_player_state(player_id)

        price_coordinates = []
        for coordinate_key, market_value in raw_price_table.items():
            card_id, rarity_tier, chase_variant = coordinate_key
            price_coordinates.append({
                "card_id": card_id,
                "rarity_tier": rarity_tier,
                "chase_variant": chase_variant,
                "market_value": market_value,
            })

        return {
            "player_id": player_state["player_id"],
            "available_packs": player_state["available_packs"],
            "slot6_pity_counter": player_state["slot6_pity_counter"],
            "default_floor_target": self.default_floor_target,
            "catalog_shelves": catalog_shelves,
            "rarity_market_values": price_coordinates,
        }

    # Spoke 2: Convert URL query qty to int and add unopened packs using the max(1, qty) check-valve.
    def purchase_pack_credits(self, player_id="DEFAULT_PLAYER", qty=1):
        safe_qty = max(1, int(qty))
        updated_state = self.catalog_repo.increment_player_packs(player_id, safe_qty)
        return {
            "status": "PACK_PURCHASE_CONFIRMED",
            "player_id": updated_state["player_id"],
            "packs_added": safe_qty,
            "available_packs": updated_state["available_packs"],
            "slot6_pity_counter": updated_state["slot6_pity_counter"],
        }

    # Zero-branch fallback cartridge when a player tries to open a pack with 0 credits left.
    def return_empty_pack_notice(self, player_state, floor_target):
        return {
            "status": "NO_PACKS_AVAILABLE",
            "player_id": player_state["player_id"],
            "pack_batch_id": None,
            "floor_target": floor_target,
            "raw_pack_value": 0.0,
            "floor_deficit_applied": 0.0,
            "final_pack_value": 0.0,
            "available_packs": player_state["available_packs"],
            "slot6_pity_counter": player_state["slot6_pity_counter"],
            "minted_cards": [],
        }

    # Straight 4-stage pack opening pipe: Roll Slots 1-6 -> Check-Valve Deficit -> Floor Shift -> CPF Mint.
    def run_six_slot_pack_pipeline(self, player_state, floor_target):
        # Stage 1: Pull pre-sorted catalog shelves and rarity price coordinates from SQLite
        player_id = player_state["player_id"]
        shelves = self.catalog_repo.load_catalog_shelves()
        prices = self.catalog_repo.load_rarity_price_table()

        # Stage 2: Resolve Slots 1-4 forward, Slot 5 reverse, and Slot 6 reverse with 10-pack pity
        pack_cards = self.probability_roller.pull_forward_slots_one_to_four(shelves, prices)
        pack_cards.append(self.probability_roller.resolve_slot_five_reverse(shelves, prices, pack_cards))
        slot_six_card, next_pity = self.probability_roller.resolve_slot_six_reverse(
            player_state, shelves, prices, pack_cards
        )
        pack_cards.append(slot_six_card)

        # Stage 3: Measure $5.00 floor check-valve deficit and upgrade highest eligible gear in one pass
        raw_pack_value = round(sum(card["market_value"] for card in pack_cards), 2)
        self.floor_check_valve.minimum_pack_floor = floor_target
        floor_deficit = self.floor_check_valve.calculate_floor_deficit(pack_cards)
        final_pack = self.floor_check_valve.shift_pack_to_value_floor(pack_cards, floor_deficit, prices)
        final_pack_value = round(sum(card["market_value"] for card in final_pack), 2)

        # Stage 4: Commit 6 unique CPF serial rows to account_vault and return the minted pack summary
        minted_cards = self.vault_minter.mint_pack_to_account_vault(player_id, final_pack, next_pity)
        updated_state = self.catalog_repo.get_player_state(player_id)
        return {
            "status": "PACK_OPENED_AND_MINTED",
            "player_id": player_id,
            "pack_batch_id": minted_cards[0]["pack_batch_id"],
            "floor_target": floor_target,
            "raw_pack_value": raw_pack_value,
            "floor_deficit_applied": floor_deficit,
            "final_pack_value": final_pack_value,
            "available_packs": updated_state["available_packs"],
            "slot6_pity_counter": updated_state["slot6_pity_counter"],
            "minted_cards": minted_cards,
        }

    # Spoke 3: Route pack opening through a 2-slot dispatch shelf (0 = empty balance, 1 = active credit).
    def open_booster_pack_hub(self, player_id="DEFAULT_PLAYER", floor_target=5.00):
        player_state = self.catalog_repo.get_player_state(player_id)
        has_pack_credit = int(player_state["available_packs"] > 0)
        open_dispatch_shelf = (
            self.return_empty_pack_notice,
            self.run_six_slot_pack_pipeline,
        )
        return open_dispatch_shelf[has_pack_credit](player_state, float(floor_target))

    # Spoke 4: Return the player's minted CPF card ledger with optional rarity and category filters.
    def fetch_player_vault(self, player_id="DEFAULT_PLAYER", rarity_tier=None, pool_category=None):
        vault_cards = self.catalog_repo.load_account_vault(player_id, rarity_tier, pool_category)
        player_state = self.catalog_repo.get_player_state(player_id)
        total_vault_value = round(sum(card["locked_market_value"] for card in vault_cards), 2)
        return {
            "player_id": player_state["player_id"],
            "available_packs": player_state["available_packs"],
            "slot6_pity_counter": player_state["slot6_pity_counter"],
            "active_filters": {
                "rarity_tier": rarity_tier,
                "pool_category": pool_category,
            },
            "total_minted_cards": len(vault_cards),
            "total_vault_value": total_vault_value,
            "vault_cards": vault_cards,
        }

    # Spoke 5: Wipe minted vault rows and restore the starting 3-pack balance and 0 pity baseline.
    def reset_player_vault(self, player_id="DEFAULT_PLAYER"):
        reset_state = self.catalog_repo.reset_player_sandbox(player_id)
        return {
            "status": "VAULT_RESET_CONFIRMED",
            "player_id": reset_state["player_id"],
            "available_packs": reset_state["available_packs"],
            "slot6_pity_counter": reset_state["slot6_pity_counter"],
        }


# UML Router Class: Serves the Pack Forge web client at / alongside the JSON API routes.
class PackAPIRouter:
    def __init__(self, pack_facade):
        self.router = APIRouter()
        self.pack_facade = pack_facade
        self.router.add_api_route("/", self.serve_forge_web_ui, methods=["GET", "HEAD"], include_in_schema=False)
        self.router.add_api_route("/api/catalog", self.get_catalog, methods=["GET"])
        self.router.add_api_route("/api/packs/buy", self.post_buy_packs, methods=["POST"])
        self.router.add_api_route("/api/packs/open", self.post_open_pack, methods=["POST"])
        self.router.add_api_route("/api/vault", self.get_account_vault, methods=["GET"])
        self.router.add_api_route("/api/reset", self.post_reset_vault, methods=["POST"])

    # Serve the single-window web viewer directly from the root server URL.
    def serve_forge_web_ui(self):
        return FileResponse(INDEX_HTML_PATH)

    # Delegate GET /api/catalog requests directly to PackForgeFacade.
    def get_catalog(self, player_id="DEFAULT_PLAYER"):
        return self.pack_facade.fetch_public_catalog(player_id)

    # Delegate POST /api/packs/buy requests directly to PackForgeFacade.
    def post_buy_packs(self, player_id="DEFAULT_PLAYER", qty=1):
        return self.pack_facade.purchase_pack_credits(player_id, qty)

    # Delegate POST /api/packs/open requests directly to PackForgeFacade.
    def post_open_pack(self, player_id="DEFAULT_PLAYER"):
        return self.pack_facade.open_booster_pack_hub(player_id)

    # Delegate GET /api/vault ledger queries with optional filter parameters to PackForgeFacade.
    def get_account_vault(
        self,
        player_id="DEFAULT_PLAYER",
        rarity_tier: Optional[int] = None,
        pool_category: Optional[str] = None,
    ):
        return self.pack_facade.fetch_player_vault(player_id, rarity_tier, pool_category)

    # Delegate POST /api/reset requests to clear minted vault rows back to a fresh 3-pack start.
    def post_reset_vault(self, player_id="DEFAULT_PLAYER"):
        return self.pack_facade.reset_player_vault(player_id)


app = FastAPI(
    title="Collectible Pack Forge API",
    description="Server-Side 6-Card Booster Pack Probability, Valuation & Minting Engine",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
pack_facade = PackForgeFacade()
pack_api_router = PackAPIRouter(pack_facade)
app.include_router(pack_api_router.router)


# Local Endpoint Verification Spoke: Test 3 pack opens, 0-pack guard, and filtered vault queries.
def verify_milestone_two_endpoints():
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_db = os.path.join(temp_dir, "test_main_forge.db")
        test_facade = PackForgeFacade(db_path=temp_db)
        test_router = PackAPIRouter(test_facade)

        opened_results = [test_router.post_open_pack("DEFAULT_PLAYER") for _ in range(3)]
        empty_attempt = test_router.post_open_pack("DEFAULT_PLAYER")
        full_vault = test_router.get_account_vault("DEFAULT_PLAYER")
        gear_only_vault = test_router.get_account_vault("DEFAULT_PLAYER", pool_category="SERIES_GEAR")
        min_pack_val = min(result["final_pack_value"] for result in opened_results)

        print(
            f"API Hub Self-Check -> 3 Packs Opened (Lowest Pack: ${min_pack_val:.2f}) | "
            f"4th Empty Call Status: {empty_attempt['status']}"
        )
        print(
            f"Vault Ledger Check -> Total Minted CPF Cards: {full_vault['total_minted_cards']} "
            f"(${full_vault['total_vault_value']:.2f}) | Filtered Gear Rows: {gear_only_vault['total_minted_cards']}"
        )


if __name__ == "__main__":
    verify_milestone_two_endpoints()
    uvicorn.run(app, host="127.0.0.1", port=8000)