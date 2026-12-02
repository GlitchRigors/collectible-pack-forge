# Collectible Pack Forge - Server-Side SQLite Schema & Seed Engine (backend/database.py)
# Author: Lee Klasinski | Copyright (c) 2026 Lee Klasinski. All Rights Reserved.

import os
import sqlite3

DB_FILE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pack_forge.db")


# Master Hub: Open the local SQLite file and build the 4 Series-1 relational tables on startup.
def initialize_database_hub(db_path=DB_FILE_PATH):
    # Step 1: Open the in-process SQLite file and turn on foreign-key protection
    db_connection = open_sqlite_connection(db_path)

    # Step 2: Build the 4 relational tables (catalog, rarity prices, player state, account vault)
    create_four_relational_tables(db_connection)

    # Step 3: Save schema changes and return the active database connection
    db_connection.commit()
    return db_connection


# Spoke 1: Open the local SQLite file, map rows by column name, and turn foreign keys on.
def open_sqlite_connection(db_path=DB_FILE_PATH):
    db_connection = sqlite3.connect(db_path)
    db_connection.row_factory = sqlite3.Row
    db_connection.execute("PRAGMA foreign_keys = 1;")
    return db_connection


# Spoke 2: Build the 4 relational tables required by the Series-1 catalog and CPF vault.
def create_four_relational_tables(db_connection):
    cursor = db_connection.cursor()

    # Table 1: Master Series-1 item catalog across Resource, Gear, Chase Character, and Store pools
    cursor.execute("""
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
    """)

    # Table 2: Relational coordinate price shelf mapping (card_id, rarity_tier, chase_variant) to USD
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS rarity_market_values (
            card_id TEXT NOT NULL,
            rarity_tier INTEGER NOT NULL,
            chase_variant TEXT NOT NULL DEFAULT 'NONE',
            market_value REAL NOT NULL,
            PRIMARY KEY (card_id, rarity_tier, chase_variant),
            FOREIGN KEY (card_id) REFERENCES catalog_items(card_id) ON DELETE CASCADE
        );
    """)

    # Table 3: Player pack balance and 10-pack Slot 6 Onyx pity counter (0 through 9)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS player_state (
            player_id TEXT PRIMARY KEY,
            available_packs INTEGER NOT NULL DEFAULT 3,
            slot6_pity_counter INTEGER NOT NULL DEFAULT 0
        );
    """)

    # Table 4: Master ownership ledger storing server-minted CPF serial numbers
    cursor.execute("""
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
    """)


# Spoke 3: Verify T1 schema health by checking foreign_keys status and listing all 4 tables.
def verify_schema_health(db_path=DB_FILE_PATH):
    db_connection = initialize_database_hub(db_path)
    foreign_key_flag = db_connection.execute("PRAGMA foreign_keys;").fetchone()[0]
    table_rows = db_connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
    ).fetchall()
    table_names = [row["name"] for row in table_rows]
    db_connection.close()
    print(f"T1 Verification -> PRAGMA foreign_keys: {foreign_key_flag} | Tables: {table_names}")


if __name__ == "__main__":
    verify_schema_health()