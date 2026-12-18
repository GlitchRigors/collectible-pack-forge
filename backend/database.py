# Collectible Pack Forge - Server-Side SQLite Schema & Seed Engine (backend/database.py)
# Author: Lee Klasinski | Copyright (c) 2026 Lee Klasinski. All Rights Reserved.

import os
import sqlite3

DB_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pack_forge.db")

# Pre-sorted Series-1 catalog seed tuples (21 items: 8 standard gear, 5 signature chase gear, 2 chase chars, 3 resources, 3 store):
# (card_id, item_name, pool_category, gear_subtype, has_full_art, has_hologram, innate_trait_count, image_key)
SERIES_ONE_CATALOG_SEED = [
    ("RES-01", "Titanium Alloy Chunk", "RESOURCE", "CHUNK", 0, 0, 0, "res_titanium_chunk"),
    ("RES-02", "Refined Carbon Case", "RESOURCE", "CASE", 0, 0, 0, "res_carbon_case"),
    ("RES-03", "Titanium Alloy Crate", "RESOURCE", "CRATE", 0, 0, 0, "res_titanium_crate"),
    ("GEAR-01", "Severance Resonance Rapier", "SERIES_GEAR", "WEAPON", 1, 1, 2, "gear_severance_rapier"),
    ("GEAR-02", "Twin Resonance Pistols", "SERIES_GEAR", "WEAPON", 1, 1, 2, "gear_twin_pistols"),
    ("GEAR-03", "Aegis Kite Shield", "SERIES_GEAR", "ARMOR", 0, 0, 1, "gear_aegis_shield"),
    ("GEAR-04", "Vanguard Thermal Cloak", "SERIES_GEAR", "ARMOR", 0, 0, 1, "gear_thermal_cloak"),
    ("GEAR-05", "Harmonic Plasma Torch", "SERIES_GEAR", "TOOL", 0, 0, 1, "gear_plasma_torch"),
    ("GEAR-06", "Five-Needle Tether Injector", "SERIES_GEAR", "TOOL", 1, 0, 1, "gear_tether_injector"),
    ("GEAR-07", "Quantum Conduit Spanner", "SERIES_GEAR", "TOOL", 0, 0, 1, "gear_conduit_spanner"),
    ("GEAR-08", "Tactical Recon Hound", "SERIES_GEAR", "FAMILIAR", 1, 1, 2, "gear_recon_hound"),
    ("GEAR-09", "Obsidian Sentinel Drake", "SERIES_GEAR", "FAMILIAR", 1, 1, 2, "gear_sentinel_drake"),
    ("GEAR-10", "Ironclad Ballistic Greaves", "SERIES_GEAR", "ARMOR", 0, 0, 1, "gear_ballistic_greaves"),
    ("GEAR-11", "Vibro Sword", "SERIES_GEAR", "WEAPON", 0, 0, 1, "gear_vibro_sword"),
    ("GEAR-12", "Ballistic Pulse Sidearm", "SERIES_GEAR", "WEAPON", 0, 0, 1, "gear_pulse_sidearm"),
    ("GEAR-13", "Field Recon Drone", "SERIES_GEAR", "FAMILIAR", 0, 0, 1, "gear_recon_drone"),
    ("CHASE-01", "Valen - Sovereign Vanguard", "CHASE_CHARACTER", "CHARACTER", 1, 1, 2, "chase_valen_vanguard"),
    ("CHASE-02", "Astrid - Shieldmaiden of the Rift", "CHASE_CHARACTER", "CHARACTER", 1, 1, 2, "chase_astrid_shieldmaiden"),
    ("STORE-01", "Blank Character Cartridge", "STORE_ITEM", "CONSUMABLE", 0, 0, 0, "store_blank_cartridge"),
    ("STORE-02", "Obsidian Dice Skin Pack", "STORE_ITEM", "CONSUMABLE", 0, 0, 0, "store_obsidian_dice"),
    ("STORE-03", "Gambler's Fate Reroll Kit", "STORE_ITEM", "CONSUMABLE", 0, 0, 0, "store_gamblers_fate"),
]

# Pre-sorted coordinate price shelves by pool category and variant type
BASE_TIER_SHELVES = {
    "RESOURCE": [(1, 0.25), (2, 0.50), (3, 0.90), (4, 1.50), (5, 2.25), (6, 3.50)],
    "SERIES_GEAR": [(1, 0.35), (2, 0.75), (3, 1.60), (4, 3.25), (5, 6.50), (6, 12.00)],
    "CHASE_CHARACTER": [],
    "STORE_ITEM": [],
}
FULL_ART_SHELF = {"SERIES_GEAR": 18.00, "CHASE_CHARACTER": 25.00}
HOLOGRAM_SHELF = {"SERIES_GEAR": 28.00, "CHASE_CHARACTER": 45.00}
STORE_PRICE_SHELF = {"STORE-01": 4.99, "STORE-02": 3.99, "STORE-03": 1.99}

FOUR_TABLE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS catalog_items (
    card_id TEXT PRIMARY KEY,
    item_name TEXT NOT NULL,
    pool_category TEXT NOT NULL,
    gear_subtype TEXT NOT NULL,
    has_full_art INTEGER NOT NULL DEFAULT 0,
    has_hologram INTEGER NOT NULL DEFAULT 0,
    innate_trait_count INTEGER NOT NULL DEFAULT 0,
    image_key TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rarity_market_values (
    card_id TEXT NOT NULL,
    rarity_tier INTEGER NOT NULL,
    chase_variant TEXT NOT NULL DEFAULT 'NONE',
    market_value REAL NOT NULL,
    PRIMARY KEY (card_id, rarity_tier, chase_variant),
    FOREIGN KEY (card_id) REFERENCES catalog_items(card_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS player_state (
    player_id TEXT PRIMARY KEY,
    available_packs INTEGER NOT NULL DEFAULT 3,
    slot6_pity_counter INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS account_vault (
    serial_number TEXT PRIMARY KEY,
    player_id TEXT NOT NULL,
    pack_batch_id TEXT NOT NULL,
    card_id TEXT NOT NULL,
    rarity_tier INTEGER NOT NULL,
    chase_variant TEXT NOT NULL,
    unlocked_skill_columns INTEGER NOT NULL,
    locked_market_value REAL NOT NULL,
    minted_at_utc TEXT NOT NULL,
    FOREIGN KEY (player_id) REFERENCES player_state(player_id),
    FOREIGN KEY (card_id) REFERENCES catalog_items(card_id)
);
"""


# Master Hub: Open the local SQLite file, build the 4 tables, and idempotently seed Series-1 shelves.
def initialize_database_hub(db_path=DB_FILE_PATH):
    # Step 1: Open the in-process SQLite file and turn on foreign-key protection
    db_connection = open_sqlite_connection(db_path)

    # Step 2: Build the 4 relational tables (catalog, rarity prices, player state, account vault)
    create_four_relational_tables(db_connection)

    # Step 3: Populate the 21 Series-1 items, valid price coordinates, and default player state
    seed_series_one_shelves(db_connection)

    # Step 4: Save schema and seed changes and return the active database connection
    db_connection.commit()
    return db_connection


# Spoke 1: Open the local SQLite file, map rows by column name, and turn foreign keys on.
def open_sqlite_connection(db_path=DB_FILE_PATH):
    db_connection = sqlite3.connect(db_path)
    db_connection.row_factory = sqlite3.Row
    db_connection.execute("PRAGMA foreign_keys = 1;")
    return db_connection


# Spoke 2: Build all 4 relational tables in a single schema pass and keep foreign keys active.
def create_four_relational_tables(db_connection):
    db_connection.executescript(FOUR_TABLE_SCHEMA_SQL)
    db_connection.execute("PRAGMA foreign_keys = 1;")


# Spoke 3: Build valid (card_id, rarity_tier, chase_variant, market_value) rows.
# Signature chase items (has_full_art or has_hologram) skip base Tiers 1-6 so they never exist as Commons.
def build_price_coordinate_rows():
    price_rows = []
    for card_id, _, pool_category, _, has_full_art, has_hologram, _, _ in SERIES_ONE_CATALOG_SEED:
        is_chase_exclusive = (has_full_art == 1 or has_hologram == 1)

        if not is_chase_exclusive:
            for rarity_tier, usd_price in BASE_TIER_SHELVES[pool_category]:
                price_rows.append((card_id, rarity_tier, "NONE", usd_price))

        if card_id in STORE_PRICE_SHELF:
            price_rows.append((card_id, 0, "NONE", STORE_PRICE_SHELF[card_id]))
        if has_full_art == 1:
            price_rows.append((card_id, 6, "FULL_ART", FULL_ART_SHELF[pool_category]))
        if has_hologram == 1:
            price_rows.append((card_id, 6, "HOLOGRAM", HOLOGRAM_SHELF[pool_category]))
    return price_rows


# Spoke 4: Seed the 21 Series-1 items, clean any base-tier rows off chase items, and seed prices.
def seed_series_one_shelves(db_connection):
    db_connection.executemany(
        "INSERT OR IGNORE INTO catalog_items VALUES (?, ?, ?, ?, ?, ?, ?, ?);",
        SERIES_ONE_CATALOG_SEED,
    )
    db_connection.execute(
        """
        DELETE FROM rarity_market_values
        WHERE chase_variant = 'NONE'
          AND card_id IN (
              SELECT card_id FROM catalog_items WHERE has_full_art = 1 OR has_hologram = 1
          );
        """
    )
    db_connection.executemany(
        "INSERT OR IGNORE INTO rarity_market_values VALUES (?, ?, ?, ?);",
        build_price_coordinate_rows(),
    )
    db_connection.execute(
        "INSERT OR IGNORE INTO player_state VALUES ('DEFAULT_PLAYER', 3, 0);"
    )


# UML Data Access Spoke Class: Loads pre-sorted catalog coordinate shelves, price tables, and player state.
class CatalogShelfRepository:
    def __init__(self, db_path=DB_FILE_PATH):
        self.db_path = db_path

    # Group the seeded catalog items into 4 pre-sorted coordinate shelves by pool_category.
    def load_catalog_shelves(self):
        with open_sqlite_connection(self.db_path) as db_connection:
            catalog_rows = db_connection.execute(
                "SELECT * FROM catalog_items ORDER BY card_id;"
            ).fetchall()

        catalog_shelves = {
            "RESOURCE": [],
            "SERIES_GEAR": [],
            "CHASE_CHARACTER": [],
            "STORE_ITEM": [],
        }
        for row in catalog_rows:
            item_record = dict(row)
            catalog_shelves[item_record["pool_category"]].append(item_record)
        return catalog_shelves

    # Map (card_id, rarity_tier, chase_variant) coordinate tuples directly to USD market_value floats.
    def load_rarity_price_table(self):
        with open_sqlite_connection(self.db_path) as db_connection:
            price_rows = db_connection.execute(
                "SELECT * FROM rarity_market_values ORDER BY card_id, rarity_tier;"
            ).fetchall()

        rarity_price_table = {}
        for row in price_rows:
            coordinate_key = (row["card_id"], row["rarity_tier"], row["chase_variant"])
            rarity_price_table[coordinate_key] = row["market_value"]
        return rarity_price_table

    # Read current pack balance and Slot 6 pity counter for the target player.
    def get_player_state(self, player_id="DEFAULT_PLAYER"):
        with open_sqlite_connection(self.db_path) as db_connection:
            player_row = db_connection.execute(
                "SELECT * FROM player_state WHERE player_id = ?;",
                (player_id,),
            ).fetchone()
        return dict(player_row)

    # One-way floor check-valve: clamp purchase qty to at least 1 so negative inputs never drain packs.
    def increment_player_packs(self, player_id="DEFAULT_PLAYER", qty=1):
        clamped_qty = max(1, qty)
        with open_sqlite_connection(self.db_path) as db_connection:
            db_connection.execute(
                "UPDATE player_state SET available_packs = available_packs + ? WHERE player_id = ?;",
                (clamped_qty, player_id),
            )
            db_connection.commit()
        return self.get_player_state(player_id)

    # Clear minted vault rows and restore starting 3-pack balance and 0 pity for clean testing resets.
    def reset_player_sandbox(self, player_id="DEFAULT_PLAYER"):
        with open_sqlite_connection(self.db_path) as db_connection:
            db_connection.execute(
                "DELETE FROM account_vault WHERE player_id = ?;",
                (player_id,),
            )
            db_connection.execute(
                "UPDATE player_state SET available_packs = 3, slot6_pity_counter = 0 WHERE player_id = ?;",
                (player_id,),
            )
            db_connection.commit()
        return self.get_player_state(player_id)

    # Read minted CPF cards from account_vault with optional zero-branch SQL rarity and category filters.
    def load_account_vault(self, player_id="DEFAULT_PLAYER", rarity_tier=None, pool_category=None):
        with open_sqlite_connection(self.db_path) as db_connection:
            vault_rows = db_connection.execute(
                """
                SELECT
                    v.serial_number,
                    v.player_id,
                    v.pack_batch_id,
                    v.card_id,
                    c.item_name,
                    c.pool_category,
                    c.gear_subtype,
                    v.rarity_tier,
                    v.chase_variant,
                    c.innate_trait_count,
                    v.unlocked_skill_columns,
                    v.locked_market_value,
                    c.image_key,
                    v.minted_at_utc
                FROM account_vault v
                JOIN catalog_items c ON v.card_id = c.card_id
                WHERE v.player_id = ?
                  AND (? IS NULL OR v.rarity_tier = ?)
                  AND (? IS NULL OR c.pool_category = ?)
                ORDER BY v.minted_at_utc DESC, v.rowid DESC;
                """,
                (player_id, rarity_tier, rarity_tier, pool_category, pool_category),
            ).fetchall()
        return [dict(row) for row in vault_rows]


# Spoke 5: Verify T1 and T2 health by running cold-start twice to prove INSERT OR IGNORE idempotency.
def verify_schema_health(db_path=DB_FILE_PATH):
    initialize_database_hub(db_path).close()
    db_connection = initialize_database_hub(db_path)

    foreign_key_flag = db_connection.execute("PRAGMA foreign_keys;").fetchone()[0]
    table_rows = db_connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
    ).fetchall()
    table_names = [row["name"] for row in table_rows]
    catalog_count = db_connection.execute("SELECT COUNT(*) FROM catalog_items;").fetchone()[0]
    price_count = db_connection.execute("SELECT COUNT(*) FROM rarity_market_values;").fetchone()[0]
    db_connection.close()

    shelf_repo = CatalogShelfRepository(db_path)
    shelves = shelf_repo.load_catalog_shelves()
    player_record = shelf_repo.get_player_state("DEFAULT_PLAYER")

    print(f"T1 Verification -> PRAGMA foreign_keys: {foreign_key_flag} | Tables: {table_names}")
    print(
        f"T2 Verification -> Catalog Items: {catalog_count} "
        f"(RES:{len(shelves['RESOURCE'])}, GEAR:{len(shelves['SERIES_GEAR'])}, "
        f"CHASE:{len(shelves['CHASE_CHARACTER'])}, STORE:{len(shelves['STORE_ITEM'])}) | "
        f"Price Coordinates: {price_count} | Player State: {player_record}"
    )


if __name__ == "__main__":
    verify_schema_health()