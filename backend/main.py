# Collectible Pack Forge - FastAPI Server & PackForgeFacade Hub (backend/main.py)
# Author: Lee Klasinski | Copyright (c) 2026 Lee Klasinski. All Rights Reserved.

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from database import DB_FILE_PATH, CatalogShelfRepository, initialize_database_hub


# Master Hub Facade: Coordinates SQLite catalog shelves, price tables, and player pack state.
class PackForgeFacade:
    def __init__(self, db_path=DB_FILE_PATH):
        # Step 1: Ensure the 4 SQLite tables and 18 Series-1 items exist on cold start
        initialize_database_hub(db_path).close()

        # Step 2: Connect the data access repository and lock the $5.00 pack value floor target
        self.catalog_repo = CatalogShelfRepository(db_path)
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


# UML Router Class: Keeps HTTP endpoint wiring separated from database and pack math.
class PackAPIRouter:
    def __init__(self, pack_facade):
        self.router = APIRouter()
        self.pack_facade = pack_facade
        self.router.add_api_route("/", self.redirect_root_to_docs, methods=["GET"], include_in_schema=False)
        self.router.add_api_route("/api/catalog", self.get_catalog, methods=["GET"])
        self.router.add_api_route("/api/packs/buy", self.post_buy_packs, methods=["POST"])

    # Redirect root Render URL directly into FastAPI Swagger UI (/docs) for instant browser testing.
    def redirect_root_to_docs(self):
        return RedirectResponse(url="/docs")

    # Delegate GET /api/catalog requests directly to PackForgeFacade.
    def get_catalog(self, player_id="DEFAULT_PLAYER"):
        return self.pack_facade.fetch_public_catalog(player_id)

    # Delegate POST /api/packs/buy requests directly to PackForgeFacade.
    def post_buy_packs(self, player_id="DEFAULT_PLAYER", qty=1):
        return self.pack_facade.purchase_pack_credits(player_id, qty)


app = FastAPI(
    title="Collectible Pack Forge API",
    description="Server-Side 6-Card Booster Pack Probability, Valuation & Minting Engine",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

pack_facade = PackForgeFacade()
pack_api_router = PackAPIRouter(pack_facade)
app.include_router(pack_api_router.router)


# Spoke 3: Local self-test verifying GET /api/catalog and POST /api/packs/buy with string query input.
def verify_milestone_one_endpoints():
    before_state = pack_api_router.get_catalog("DEFAULT_PLAYER")
    before_packs = before_state["available_packs"]

    after_buy = pack_api_router.post_buy_packs("DEFAULT_PLAYER", "1")
    after_packs = after_buy["available_packs"]

    print(
        f"T3 Browser Fix Verification -> Packs Before: {before_packs} | "
        f"Packs After String '1' Buy: {after_packs}"
    )


if __name__ == "__main__":
    verify_milestone_one_endpoints()