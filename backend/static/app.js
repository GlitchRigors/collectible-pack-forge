// Collectible Pack Forge - 3D Card-Flip Stage, Vault Ledger & Header Controls (backend/static/app.js)
// Author: Lee Klasinski | Copyright (c) 2026 Lee Klasinski. All Rights Reserved.
// Architecture: Fractal-State Architecture (U.S. Patent Pending, Provisional App. No. 64/213,742)

const PITY_CAP_MAX = 10;

// 2D frame coordinate shelf: maps [chase_variant][rarity_tier] directly to its 720x1280 PNG frame.
const FRAME_ASSET_SHELF = {
    NONE: [
        "0_store_frame.png",
        "1_common_silver.png",
        "2_uncommon_green.png",
        "3_rare_blue.png",
        "4_exotic_purple.png",
        "5_legendary_gold.png",
        "6_artifact_onyx.png",
    ],
    FULL_ART: ["7_full_art.png", "7_full_art.png", "7_full_art.png", "7_full_art.png", "7_full_art.png", "7_full_art.png", "7_full_art.png"],
    HOLOGRAM: ["8_hologram.png", "8_hologram.png", "8_hologram.png", "8_hologram.png", "8_hologram.png", "8_hologram.png", "8_hologram.png"],
};

// 2D plaque layout coordinate shelf: maps [chase_variant][rarity_tier] to CSS window template A, B, or C.
const CARD_TEMPLATE_SHELF = {
    NONE: ["B", "A", "A", "A", "A", "A", "A"],
    FULL_ART: ["C", "C", "C", "C", "C", "C", "C"],
    HOLOGRAM: ["C", "C", "C", "C", "C", "C", "C"],
};

// 2D special pull header shelf: maps [chase_variant][rarity_tier] to tilted top banner tag and text.
const SPECIAL_PULL_SHELF = {
    NONE: [
        { tag: "STORE", text: "STORE PULL" },
        { tag: "NONE", text: "" },
        { tag: "NONE", text: "" },
        { tag: "NONE", text: "" },
        { tag: "NONE", text: "" },
        { tag: "NONE", text: "" },
        { tag: "ONYX", text: "ONYX PULL" },
    ],
    FULL_ART: [
        { tag: "ULTRA", text: "ULTRA PULL" },
        { tag: "ULTRA", text: "ULTRA PULL" },
        { tag: "ULTRA", text: "ULTRA PULL" },
        { tag: "ULTRA", text: "ULTRA PULL" },
        { tag: "ULTRA", text: "ULTRA PULL" },
        { tag: "ULTRA", text: "ULTRA PULL" },
        { tag: "ULTRA", text: "ULTRA PULL" },
    ],
    HOLOGRAM: [
        { tag: "ULTRA", text: "ULTRA PULL" },
        { tag: "ULTRA", text: "ULTRA PULL" },
        { tag: "ULTRA", text: "ULTRA PULL" },
        { tag: "ULTRA", text: "ULTRA PULL" },
        { tag: "ULTRA", text: "ULTRA PULL" },
        { tag: "ULTRA", text: "ULTRA PULL" },
        { tag: "ULTRA", text: "ULTRA PULL" },
    ],
};

// Readable label shelves for card plaques, ledger rows, and deck step button prompts.
const RARITY_LABEL_SHELF = [
    "STORE FIXED",
    "COMMON WHITE",
    "UNCOMMON GREEN",
    "RARE BLUE",
    "EXOTIC PURPLE",
    "LEGENDARY GOLD",
    "ARTIFACT ONYX",
];

const CATEGORY_SHORT_SHELF = {
    RESOURCE: "RESOURCE",
    SERIES_GEAR: "GEAR",
    CHASE_CHARACTER: "CHARACTER",
    STORE_ITEM: "STORE",
};

const VARIANT_BADGE_SHELF = {
    NONE: "",
    FULL_ART: " • FULL ART",
    HOLOGRAM: " • HOLOGRAM",
};

const DECK_ROLE_SHELF = ["DOCKED", "ACTIVE", "QUEUED"];

// 2D drawer state-transition matrix: [current_drawer][clicked_tab] -> next_drawer.
const DRAWER_TRANSITION_MATRIX = {
    NONE: { CURRENT: "CURRENT", LEDGER: "LEDGER" },
    CURRENT: { CURRENT: "NONE", LEDGER: "LEDGER" },
    LEDGER: { CURRENT: "CURRENT", LEDGER: "NONE" },
};

// Client display cartridge: holds live counters, 6-card deck state, and active vault filter coordinates.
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
    revealed_flags: [0, 0, 0, 0, 0, 0],
    active_card_index: 0,
    total_minted_cards: 0,
    filter_rarity_tier: "ALL",
    filter_pool_category: "ALL",
    filtered_vault_cards: [],
    filtered_vault_count: 0,
    filtered_vault_value: 0.0,
};


// Build one 3-layer 720x1280 card DOM element from its server-minted card cartridge.
function buildThreeLayerCardElement(card, cardIndex) {
    const frameFile = FRAME_ASSET_SHELF[card.chase_variant][card.rarity_tier];
    const templateCode = CARD_TEMPLATE_SHELF[card.chase_variant][card.rarity_tier];
    const pullBanner = SPECIAL_PULL_SHELF[card.chase_variant][card.rarity_tier];
    const readableRarity = RARITY_LABEL_SHELF[card.rarity_tier] + VARIANT_BADGE_SHELF[card.chase_variant];
    const categoryLabel = CATEGORY_SHORT_SHELF[card.pool_category];

    const slotEl = document.createElement("article");
    slotEl.className = "pack-card-slot";
    slotEl.dataset.slotIndex = String(cardIndex);
    slotEl.dataset.flipped = "0";
    slotEl.dataset.deckRole = DECK_ROLE_SHELF[Math.sign(cardIndex) + 1];
    slotEl.dataset.tier = String(card.rarity_tier);
    slotEl.dataset.variant = card.chase_variant;

    slotEl.innerHTML = `
        <div class="special-pull-banner" data-pull-tag="${pullBanner.tag}">${pullBanner.text}</div>
        <div class="card-3d-viewport">
            <div class="card-3d-hinge">
                <div class="card-face card-face-back">
                    <img src="/static/assets/frames/card_back.png" alt="Card Back" />
                </div>
                <div class="card-face card-face-front" data-template="${templateCode}">
                    <div class="card-art-underlay">
                        <img src="/static/assets/cards/${card.image_key}.jpg" alt="${card.item_name}" />
                    </div>
                    <div class="card-holo-foil"></div>
                    <img class="card-frame-overlay" src="/static/assets/frames/${frameFile}" alt="${readableRarity}" />
                    <div class="card-top-plaque">
                        <span class="plaque-title-text">${card.item_name}</span>
                    </div>
                    <div class="card-mid-plaque">
                        <span>${categoryLabel} • ${card.gear_subtype}</span>
                    </div>
                    <div class="card-lower-plaque">
                        <div class="lower-rarity-line">${readableRarity}</div>
                        <div class="lower-stats-line">SKILL COLS: +${card.unlocked_skill_columns} • TRAITS: ${card.innate_trait_count}</div>
                        <div class="lower-value-badge">$${card.market_value.toFixed(2)}</div>
                        <div class="lower-serial-stamp" title="${card.serial_number}">${card.serial_number}</div>
                    </div>
                    <div class="card-chase-lip">TIER ${card.rarity_tier} ONYX</div>
                </div>
            </div>
        </div>
    `;

    slotEl.addEventListener("click", handleActiveCardClick);
    return slotEl;
}


// Refresh the Current Pack (X/6) slide-up drawer list with only the cards revealed so far.
function renderCurrentPackDrawer() {
    const revealedCards = FORGE_STATE.active_pack_cards.filter(
        (_, idx) => FORGE_STATE.revealed_flags[idx] === 1
    );
    document.getElementById("current-pack-count").textContent = String(revealedCards.length);

    const emptyRowHtml = `<div class="drawer-empty-note">Flip cards on the pedestal to dock current pack pulls here.</div>`;
    const cardRowsHtml = revealedCards.map((card) => `
        <div class="drawer-card-row" data-tier="${card.rarity_tier}">
            <img class="drawer-thumb" src="/static/assets/cards/${card.image_key}.jpg" alt="${card.item_name}" />
            <div class="drawer-card-meta">
                <div class="drawer-card-title">S${card.slot_number} • ${card.item_name}</div>
                <div class="drawer-card-sub">${RARITY_LABEL_SHELF[card.rarity_tier]}${VARIANT_BADGE_SHELF[card.chase_variant]} • +${card.unlocked_skill_columns} Col</div>
                <div class="drawer-card-serial">${card.serial_number}</div>
            </div>
            <div class="drawer-card-price">$${card.market_value.toFixed(2)}</div>
        </div>
    `).join("");

    const hasRevealed = Number(revealedCards.length > 0);
    const drawerContentShelf = [emptyRowHtml, cardRowsHtml];
    document.getElementById("current-pack-list").innerHTML = drawerContentShelf[hasRevealed];
}


// Render the persistent Minted Ledger rows and filtered USD summary returned by GET /api/vault.
function renderMintedLedgerDrawer() {
    document.getElementById("vault-filtered-count").textContent = String(FORGE_STATE.filtered_vault_count);
    document.getElementById("vault-filtered-value").textContent = `$${FORGE_STATE.filtered_vault_value.toFixed(2)}`;

    const emptyVaultHtml = `<div class="drawer-empty-note">No minted CPF cards match the selected rarity or category filter.</div>`;
    const vaultRowsHtml = FORGE_STATE.filtered_vault_cards.map((card) => `
        <div class="drawer-card-row" data-tier="${card.rarity_tier}">
            <img class="drawer-thumb" src="/static/assets/cards/${card.image_key}.jpg" alt="${card.item_name}" />
            <div class="drawer-card-meta">
                <div class="drawer-card-title">${card.item_name}</div>
                <div class="drawer-card-sub">${RARITY_LABEL_SHELF[card.rarity_tier]}${VARIANT_BADGE_SHELF[card.chase_variant]} • ${CATEGORY_SHORT_SHELF[card.pool_category]}</div>
                <div class="drawer-card-serial" title="${card.serial_number}">${card.serial_number}</div>
            </div>
            <div class="drawer-card-price">$${card.locked_market_value.toFixed(2)}</div>
        </div>
    `).join("");

    const hasMatchingRows = Number(FORGE_STATE.filtered_vault_cards.length > 0);
    const vaultContentShelf = [emptyVaultHtml, vaultRowsHtml];
    document.getElementById("minted-ledger-list").innerHTML = vaultContentShelf[hasMatchingRows];
}


// Query GET /api/vault with optional rarity_tier and pool_category filters using zero if/else branches.
async function fetchFilteredVaultLedger() {
    const candidatePairs = [
        ["rarity_tier", FORGE_STATE.filter_rarity_tier],
        ["pool_category", FORGE_STATE.filter_pool_category],
    ];
    const activePairs = candidatePairs.filter((pair) => pair[1] !== "ALL");
    const queryString = new URLSearchParams(activePairs).toString();
    const hasFilters = Number(queryString.length > 0);
    const vaultUrlShelf = ["/api/vault", `/api/vault?${queryString}`];

    const response = await fetch(vaultUrlShelf[hasFilters]);
    const vaultPayload = await response.json();

    FORGE_STATE.filtered_vault_cards = vaultPayload.vault_cards;
    FORGE_STATE.filtered_vault_count = vaultPayload.total_minted_cards;
    FORGE_STATE.filtered_vault_value = vaultPayload.total_vault_value;

    // Update the outer tab total badge whenever the unfiltered full vault is queried
    const badgeCountShelf = [FORGE_STATE.total_minted_cards, vaultPayload.total_minted_cards];
    FORGE_STATE.total_minted_cards = badgeCountShelf[Number(hasFilters === 0)];

    renderMintedLedgerDrawer();
    updateHeaderAndTelemetry();
}


// Sync all 6 mounted card DOM slots with their current flip state, stack position, and deck button prompt.
function syncDeckDomCoordinates() {
    const slotElements = document.querySelectorAll("#cards-stage-grid .pack-card-slot");
    slotElements.forEach((slotEl, idx) => {
        const roleIndex = Math.sign(idx - FORGE_STATE.active_card_index) + 1;
        slotEl.dataset.deckRole = DECK_ROLE_SHELF[roleIndex];
        slotEl.dataset.flipped = String(FORGE_STATE.revealed_flags[idx]);
    });

    const slotNumber = FORGE_STATE.active_card_index + 1;
    const isFlipped = FORGE_STATE.revealed_flags[FORGE_STATE.active_card_index] || 0;
    const isFinalSlot = Number(FORGE_STATE.active_card_index >= 5);
    const nextLabels = [`NEXT CARD (${Math.min(6, slotNumber + 1)}/6)`, "VIEW 6-CARD SUMMARY"];
    const stepButtonShelf = [`FLIP CARD (${slotNumber}/6)`, nextLabels[isFinalSlot]];
    document.getElementById("deck-step-btn").textContent = stepButtonShelf[isFlipped];

    renderCurrentPackDrawer();
}


// Spoke 1: Stamp current pack counts, pity progress, drawer state, and dollar totals onto the page.
function updateHeaderAndTelemetry() {
    const viewport = document.getElementById("forge-viewport");
    viewport.dataset.stage = FORGE_STATE.active_stage;
    viewport.dataset.drawer = FORGE_STATE.active_drawer;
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
    document.getElementById("ledger-count-badge").textContent = String(FORGE_STATE.total_minted_cards);
}


// Spoke 2: Pull starting pack balance, Slot 6 pity count, and persisted SQLite vault rows on load.
async function loadInitialPlayerState() {
    const catalogRes = await fetch("/api/catalog");
    const catalogPayload = await catalogRes.json();

    FORGE_STATE.player_id = catalogPayload.player_id;
    FORGE_STATE.available_packs = catalogPayload.available_packs;
    FORGE_STATE.slot6_pity_counter = catalogPayload.slot6_pity_counter;
    renderCurrentPackDrawer();
    await fetchFilteredVaultLedger();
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


// Spoke 4B: Mount all 6 face-down cards onto the 3D deck pedestal and sync the SQLite vault ledger.
async function mountOpenedPackOnDeck(openPayload) {
    FORGE_STATE.available_packs = openPayload.available_packs;
    FORGE_STATE.slot6_pity_counter = openPayload.slot6_pity_counter;
    FORGE_STATE.empty_notice_flag = 0;
    FORGE_STATE.boost_active_flag = Number(openPayload.floor_deficit_applied > 0);
    FORGE_STATE.last_batch_label = openPayload.pack_batch_id;
    FORGE_STATE.raw_pack_value = openPayload.raw_pack_value;
    FORGE_STATE.floor_deficit_applied = openPayload.floor_deficit_applied;
    FORGE_STATE.final_pack_value = openPayload.final_pack_value;
    FORGE_STATE.active_pack_cards = openPayload.minted_cards;
    FORGE_STATE.revealed_flags = [0, 0, 0, 0, 0, 0];
    FORGE_STATE.active_card_index = 0;
    FORGE_STATE.active_stage = "DECK";
    FORGE_STATE.active_drawer = "NONE";
    FORGE_STATE.total_minted_cards += openPayload.minted_cards.length;

    const arena = document.getElementById("cards-stage-grid");
    arena.innerHTML = "";
    openPayload.minted_cards.forEach((card, idx) => {
        arena.appendChild(buildThreeLayerCardElement(card, idx));
    });

    syncDeckDomCoordinates();
    await fetchFilteredVaultLedger();
}


// Route POST /api/packs/open responses directly by status key with zero if/else branches.
const OPEN_STATUS_DISPATCH_SHELF = {
    NO_PACKS_AVAILABLE: showEmptyPackWarning,
    PACK_OPENED_AND_MINTED: mountOpenedPackOnDeck,
};


// Spoke 4: Request a server-side pack roll and dispatch the returned status cartridge.
async function openBoosterPack() {
    const response = await fetch("/api/packs/open", { method: "POST" });
    const openPayload = await response.json();
    await OPEN_STATUS_DISPATCH_SHELF[openPayload.status](openPayload);
}


// Spoke 5: Call POST /api/reset to clear minted vault rows and restore a fresh 3-pack baseline.
async function resetVaultSandbox() {
    const response = await fetch("/api/reset", { method: "POST" });
    const resetPayload = await response.json();

    FORGE_STATE.available_packs = resetPayload.available_packs;
    FORGE_STATE.slot6_pity_counter = resetPayload.slot6_pity_counter;
    FORGE_STATE.active_stage = "IDLE";
    FORGE_STATE.empty_notice_flag = 0;
    FORGE_STATE.boost_active_flag = 0;
    FORGE_STATE.last_batch_label = "READY ON PEDESTAL";
    FORGE_STATE.raw_pack_value = 0.0;
    FORGE_STATE.floor_deficit_applied = 0.0;
    FORGE_STATE.final_pack_value = 0.0;
    FORGE_STATE.active_pack_cards = [];
    FORGE_STATE.revealed_flags = [0, 0, 0, 0, 0, 0];
    FORGE_STATE.active_card_index = 0;
    FORGE_STATE.total_minted_cards = 0;
    FORGE_STATE.filter_rarity_tier = "ALL";
    FORGE_STATE.filter_pool_category = "ALL";

    document.getElementById("filter-rarity-select").value = "ALL";
    document.getElementById("filter-category-select").value = "ALL";
    document.getElementById("cards-stage-grid").innerHTML = "";

    renderCurrentPackDrawer();
    await fetchFilteredVaultLedger();
}


// Deck Step Sub-Gears: Flip active face-down card, step to next slot, or fan out all 6 in SUMMARY mode.
function flipCurrentDeckCard() {
    FORGE_STATE.revealed_flags[FORGE_STATE.active_card_index] = 1;
    syncDeckDomCoordinates();
}

function advanceDeckIndex() {
    FORGE_STATE.active_card_index = Math.min(5, FORGE_STATE.active_card_index + 1);
    syncDeckDomCoordinates();
}

function revealAllSixCards() {
    FORGE_STATE.revealed_flags = [1, 1, 1, 1, 1, 1];
    FORGE_STATE.active_stage = "SUMMARY";
    syncDeckDomCoordinates();
    updateHeaderAndTelemetry();
}

function advanceOrEnterSummary() {
    const atFinalSlot = Number(FORGE_STATE.active_card_index >= 5);
    const nextRouteShelf = [advanceDeckIndex, revealAllSixCards];
    nextRouteShelf[atFinalSlot]();
}

function stepActiveDeckCard() {
    const alreadyFlipped = FORGE_STATE.revealed_flags[FORGE_STATE.active_card_index] || 0;
    const deckStepShelf = [flipCurrentDeckCard, advanceOrEnterSummary];
    deckStepShelf[alreadyFlipped]();
}

function noopSummaryClick() {}

function handleActiveCardClick() {
    const isDeckStage = Number(FORGE_STATE.active_stage === "DECK");
    const cardClickShelf = [noopSummaryClick, stepActiveDeckCard];
    cardClickShelf[isDeckStage]();
}


// Reset the pedestal back to the floating unopened foil pack idle stage.
function returnToIdlePedestal() {
    FORGE_STATE.active_stage = "IDLE";
    FORGE_STATE.empty_notice_flag = 0;
    updateHeaderAndTelemetry();
}


// Toggle Current Pack or Minted Ledger slide-up drawers via the 2D state-transition matrix.
function toggleCurrentPackDrawer() {
    FORGE_STATE.active_drawer = DRAWER_TRANSITION_MATRIX[FORGE_STATE.active_drawer].CURRENT;
    updateHeaderAndTelemetry();
}

async function toggleMintedLedgerDrawer() {
    FORGE_STATE.active_drawer = DRAWER_TRANSITION_MATRIX[FORGE_STATE.active_drawer].LEDGER;
    updateHeaderAndTelemetry();
    await fetchFilteredVaultLedger();
}


// Update active filter coordinates from the Rarity Tier and Pool Category dropdowns and re-query SQLite.
async function handleLedgerFilterChange() {
    FORGE_STATE.filter_rarity_tier = document.getElementById("filter-rarity-select").value;
    FORGE_STATE.filter_pool_category = document.getElementById("filter-category-select").value;
    await fetchFilteredVaultLedger();
}


// Master Hub: Wire pedestal, 3D deck, drawer tabs, vault reset, and SQLite vault filters on startup.
function bootPackForgeHub() {
    document.getElementById("buy-pack-btn").addEventListener("click", buyPackCredits);
    document.getElementById("reset-vault-btn").addEventListener("click", resetVaultSandbox);
    document.getElementById("open-pack-btn").addEventListener("click", openBoosterPack);
    document.getElementById("open-next-pack-btn").addEventListener("click", openBoosterPack);
    document.getElementById("deck-step-btn").addEventListener("click", stepActiveDeckCard);
    document.getElementById("reveal-all-btn").addEventListener("click", revealAllSixCards);
    document.getElementById("reset-pedestal-btn").addEventListener("click", returnToIdlePedestal);
    document.getElementById("tab-current-pack").addEventListener("click", toggleCurrentPackDrawer);
    document.getElementById("tab-minted-ledger").addEventListener("click", toggleMintedLedgerDrawer);
    document.getElementById("filter-rarity-select").addEventListener("change", handleLedgerFilterChange);
    document.getElementById("filter-category-select").addEventListener("change", handleLedgerFilterChange);
    loadInitialPlayerState();
}

window.addEventListener("DOMContentLoaded", bootPackForgeHub);