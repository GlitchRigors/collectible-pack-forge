// Collectible Pack Forge - Frontend State & Header Controls (backend/static/app.js)
// Author: Lee Klasinski | Copyright (c) 2026 Lee Klasinski. All Rights Reserved.
// Architecture: Fractal-State Architecture (U.S. Patent Pending, Provisional App. No. 64/213,742)

const PITY_CAP_MAX = 10;

// Client display cartridge: holds live counters and UI flags returned by the FastAPI server.
const FORGE_STATE = {
    player_id: "DEFAULT_PLAYER",
    available_packs: 0,
    slot6_pity_counter: 0,
    active_stage: "IDLE",
    active_drawer: "NONE",
    empty_notice_flag: 0,
    boost_active_flag: 0,
    last_batch_label: "READY ON PEDESTAL",
    raw_pack_value: 0.0,
    floor_deficit_applied: 0.0,
    final_pack_value: 0.0,
    active_pack_cards: [],
    total_minted_cards: 0,
};


// Spoke 1: Stamp current pack counts, pity progress, and dollar totals onto the page.
function updateHeaderAndTelemetry() {
    const viewport = document.getElementById("forge-viewport");
    viewport.dataset.stage = FORGE_STATE.active_stage;
    viewport.dataset.notice = String(FORGE_STATE.empty_notice_flag);
    viewport.dataset.boosted = String(FORGE_STATE.boost_active_flag);

    // Clamp Slot 6 pity bar width between 0% and 100% with a two-sided check-valve
    const clampedPityPct = Math.min(100, Math.max(0, (FORGE_STATE.slot6_pity_counter / PITY_CAP_MAX) * 100));
    document.getElementById("available-packs-count").textContent = String(FORGE_STATE.available_packs);
    document.getElementById("pity-counter-text").textContent = `${FORGE_STATE.slot6_pity_counter} / ${PITY_CAP_MAX}`;
    document.getElementById("pity-fill-bar").style.width = `${clampedPityPct}%`;

    document.getElementById("batch-id-text").textContent = FORGE_STATE.last_batch_label;
    document.getElementById("raw-value-text").textContent = `$${FORGE_STATE.raw_pack_value.toFixed(2)}`;
    document.getElementById("deficit-boost-text").textContent = `+$${FORGE_STATE.floor_deficit_applied.toFixed(2)}`;
    document.getElementById("final-value-text").textContent = `$${FORGE_STATE.final_pack_value.toFixed(2)}`;
    document.getElementById("current-pack-count").textContent = String(FORGE_STATE.active_pack_cards.length);
    document.getElementById("ledger-count-badge").textContent = String(FORGE_STATE.total_minted_cards);
}


// Spoke 2: Pull starting pack balance, Slot 6 pity count, and vault card total from FastAPI on load.
async function loadInitialPlayerState() {
    const [catalogRes, vaultRes] = await Promise.all([
        fetch("/api/catalog"),
        fetch("/api/vault"),
    ]);
    const catalogPayload = await catalogRes.json();
    const vaultPayload = await vaultRes.json();

    FORGE_STATE.player_id = catalogPayload.player_id;
    FORGE_STATE.available_packs = catalogPayload.available_packs;
    FORGE_STATE.slot6_pity_counter = catalogPayload.slot6_pity_counter;
    FORGE_STATE.total_minted_cards = vaultPayload.total_minted_cards;
    updateHeaderAndTelemetry();
}


// Spoke 3: Call POST /api/packs/buy, clear any 0-pack warning, and pulse the pack balance pill.
async function buyPackCredits() {
    const response = await fetch("/api/packs/buy?qty=1", { method: "POST" });
    const purchasePayload = await response.json();

    FORGE_STATE.available_packs = purchasePayload.available_packs;
    FORGE_STATE.slot6_pity_counter = purchasePayload.slot6_pity_counter;
    FORGE_STATE.empty_notice_flag = 0;
    updateHeaderAndTelemetry();

    const pill = document.getElementById("pack-balance-pill");
    pill.dataset.pulse = "1";
    window.setTimeout(() => { pill.dataset.pulse = "0"; }, 260);
}


// Spoke 4A: Show the NO_PACKS_AVAILABLE warning banner when the player tries to open at 0 credits.
function showEmptyPackWarning(openPayload) {
    FORGE_STATE.available_packs = openPayload.available_packs;
    FORGE_STATE.empty_notice_flag = 1;
    FORGE_STATE.last_batch_label = "NO_PACKS_AVAILABLE";
    updateHeaderAndTelemetry();
}


// Spoke 4B: Record the newly minted pack totals, floor boost, and updated pity count from FastAPI.
function recordOpenedPackSummary(openPayload) {
    FORGE_STATE.available_packs = openPayload.available_packs;
    FORGE_STATE.slot6_pity_counter = openPayload.slot6_pity_counter;
    FORGE_STATE.empty_notice_flag = 0;
    FORGE_STATE.boost_active_flag = Number(openPayload.floor_deficit_applied > 0);
    FORGE_STATE.last_batch_label = openPayload.pack_batch_id;
    FORGE_STATE.raw_pack_value = openPayload.raw_pack_value;
    FORGE_STATE.floor_deficit_applied = openPayload.floor_deficit_applied;
    FORGE_STATE.final_pack_value = openPayload.final_pack_value;
    FORGE_STATE.active_pack_cards = openPayload.minted_cards;
    FORGE_STATE.total_minted_cards += openPayload.minted_cards.length;
    updateHeaderAndTelemetry();
}


// Route POST /api/packs/open responses directly by status key with zero if/else branches.
const OPEN_STATUS_DISPATCH_SHELF = {
    NO_PACKS_AVAILABLE: showEmptyPackWarning,
    PACK_OPENED_AND_MINTED: recordOpenedPackSummary,
};


// Spoke 4: Request a server-side pack roll and dispatch the returned status cartridge.
async function openBoosterPack() {
    const response = await fetch("/api/packs/open", { method: "POST" });
    const openPayload = await response.json();
    OPEN_STATUS_DISPATCH_SHELF[openPayload.status](openPayload);
}


// Master Hub: Wire header buttons and load initial player state once the page finishes loading.
function bootPackForgeHub() {
    document.getElementById("buy-pack-btn").addEventListener("click", buyPackCredits);
    document.getElementById("open-pack-btn").addEventListener("click", openBoosterPack);
    loadInitialPlayerState();
}

window.addEventListener("DOMContentLoaded", bootPackForgeHub);