# Collectible Pack Forge - FastAPI Server & PackForgeFacade Hub (backend/main.py)
# Author: Lee Klasinski | Copyright (c) 2026 Lee Klasinski. All Rights Reserved.

from fastapi import APIRouter, FastAPI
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


# UML Router Class: Keeps HTTP endpoint wiring separated from database and pack math.
class PackAPIRouter:
    def __init__(self, pack_facade):
        self.router = APIRouter()
        self.pack_facade = pack_facade
        self.router.add_api_route("/api/catalog", self.get_catalog, methods=["GET"])

    # Delegate GET /api/catalog requests directly to PackForgeFacade.
    def get_catalog(self, player_id="DEFAULT_PLAYER"):
        return self.pack_facade.fetch_public_catalog(player_id)


app = FastAPI(
    title="Collectible Pack Forge API",
    description="Server-Side 6-Card Booster Pack Probability, Valuation & Minting Engine",
    version="1.0.0",
)

pack_facade = PackForgeFacade()
pack_api_router = PackAPIRouter(pack_facade)
app.include_router(pack_api_router.router)


# Spoke 2: Quick local self-test when hitting Play in VS Code.
def verify_catalog_endpoint():
    payload = pack_api_router.get_catalog("DEFAULT_PLAYER")
    shelf_names = list(payload["catalog_shelves"].keys())
    price_total = len(payload["rarity_market_values"])
    pack_count = payload["available_packs"]
    print(
        f"T3 Part A Verification -> Shelves: {shelf_names} | "
        f"Prices: {price_total} | Available Packs: {pack_count}"
    )


if __name__ == "__main__":
    verify_catalog_endpoint()