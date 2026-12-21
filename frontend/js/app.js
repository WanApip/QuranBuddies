"use strict";

/* ========================================
   1. JUZ 30 SURAH DIRECTORY
======================================== */

const surahs = [
    { number: 78, name: "An-Naba'", arabic: "النبأ", ayahs: 40 },
    { number: 79, name: "An-Nazi'at", arabic: "النازعات", ayahs: 46 },
    { number: 80, name: "'Abasa", arabic: "عبس", ayahs: 42 },
    { number: 81, name: "At-Takwir", arabic: "التكوير", ayahs: 29 },
    { number: 82, name: "Al-Infitar", arabic: "الانفطار", ayahs: 19 },
    { number: 83, name: "Al-Mutaffifin", arabic: "المطففين", ayahs: 36 },
    { number: 84, name: "Al-Inshiqaq", arabic: "الانشقاق", ayahs: 25 },
    { number: 85, name: "Al-Buruj", arabic: "البروج", ayahs: 22 },
    { number: 86, name: "At-Tariq", arabic: "الطارق", ayahs: 17 },
    { number: 87, name: "Al-A'la", arabic: "الأعلى", ayahs: 19 },
    { number: 88, name: "Al-Ghashiyah", arabic: "الغاشية", ayahs: 26 },
    { number: 89, name: "Al-Fajr", arabic: "الفجر", ayahs: 30 },
    { number: 90, name: "Al-Balad", arabic: "البلد", ayahs: 20 },
    { number: 91, name: "Ash-Shams", arabic: "الشمس", ayahs: 15 },
    { number: 92, name: "Al-Layl", arabic: "الليل", ayahs: 21 },
    { number: 93, name: "Ad-Duha", arabic: "الضحى", ayahs: 11 },
    { number: 94, name: "Ash-Sharh", arabic: "الشرح", ayahs: 8 },
    { number: 95, name: "At-Tin", arabic: "التين", ayahs: 8 },
    { number: 96, name: "Al-'Alaq", arabic: "العلق", ayahs: 19 },
    { number: 97, name: "Al-Qadr", arabic: "القدر", ayahs: 5 },
    { number: 98, name: "Al-Bayyinah", arabic: "البينة", ayahs: 8 },
    { number: 99, name: "Az-Zalzalah", arabic: "الزلزلة", ayahs: 8 },
    { number: 100, name: "Al-'Adiyat", arabic: "العاديات", ayahs: 11 },
    { number: 101, name: "Al-Qari'ah", arabic: "القارعة", ayahs: 11 },
    { number: 102, name: "At-Takathur", arabic: "التكاثر", ayahs: 8 },
    { number: 103, name: "Al-'Asr", arabic: "العصر", ayahs: 3 },
    { number: 104, name: "Al-Humazah", arabic: "الهمزة", ayahs: 9 },
    { number: 105, name: "Al-Fil", arabic: "الفيل", ayahs: 5 },
    { number: 106, name: "Quraysh", arabic: "قريش", ayahs: 4 },
    { number: 107, name: "Al-Ma'un", arabic: "الماعون", ayahs: 7 },
    { number: 108, name: "Al-Kawthar", arabic: "الكوثر", ayahs: 3 },
    { number: 109, name: "Al-Kafirun", arabic: "الكافرون", ayahs: 6 },
    { number: 110, name: "An-Nasr", arabic: "النصر", ayahs: 3 },
    { number: 111, name: "Al-Masad", arabic: "المسد", ayahs: 5 },
    { number: 112, name: "Al-Ikhlas", arabic: "الإخلاص", ayahs: 4 },
    { number: 113, name: "Al-Falaq", arabic: "الفلق", ayahs: 5 },
    { number: 114, name: "An-Nas", arabic: "الناس", ayahs: 6 }
];


/* ========================================
   2. DOM ELEMENTS
======================================== */

const mainContent = document.getElementById("main-content");
const buddyContext = document.getElementById("buddy-context");
const buddyStatus = document.getElementById("buddy-status");
const messageInput = document.getElementById("message-input");
const chatForm = document.getElementById("chat-form");

const originalHomepage = mainContent.innerHTML;


/* ========================================
   3. APPLICATION STATE
======================================== */

let selectedSurah = null;
let currentView = "home";
let directoryMode = "read";

const modeNames = {
    read: "Read",
    tajwid: "Tajwid",
    stories: "Stories",
    feelings: "Feelings",
    translation: "Translation"
};


/* ========================================
   4. CREATE A SURAH CARD
======================================== */

function createSurahCard(surah) {

    const button = document.createElement("button");

    button.type = "button";
    button.className = "surah-card";
    button.dataset.surah = surah.number;

    const number = document.createElement("span");
    number.className = "surah-number";
    number.textContent = surah.number;

    const arabic = document.createElement("span");
    arabic.className = "surah-arabic";
    arabic.lang = "ar";
    arabic.dir = "rtl";
    arabic.textContent = surah.arabic;

    const name = document.createElement("span");
    name.className = "surah-name";
    name.textContent = surah.name;

    button.append(number, arabic, name);

    return button;

}


/* ========================================
   5. UPDATE ACTIVE NAVIGATION
======================================== */

function updateNavigation(view) {

    document.querySelectorAll(".nav-link").forEach(button => {

        const target = view === "all" ? directoryMode : view;

        const active = button.dataset.view === target;

        button.classList.toggle("active", active);

        if (active) {
            button.setAttribute("aria-current", "page");
        } else {
            button.removeAttribute("aria-current");
        }

    });

}


/* ========================================
   6. UPDATE BUDDY CONTEXT
======================================== */

function updateBuddyContext() {

    if (selectedSurah) {

        buddyContext.hidden = false;

        buddyContext.textContent =
            `Context: ${selectedSurah.name} (${selectedSurah.number})`;

        messageInput.placeholder =
            `Ask about ${selectedSurah.name}...`;

    } else if (currentView === "all") {
        buddyContext.hidden = false;
        buddyContext.textContent = `Choose a Surah · ${modeNames[directoryMode]}`;
        messageInput.placeholder = "Ask Buddy...";
    } else if (currentView !== "home") {

        buddyContext.hidden = false;

        buddyContext.textContent =
            `Mode: ${modeNames[currentView] || currentView}`;

        messageInput.placeholder = "Ask Buddy...";

    } else {

        buddyContext.hidden = true;

        buddyContext.textContent = "";

        messageInput.placeholder = "Type a message...";

    }

}


/* ========================================
   7. SHOW HOMEPAGE
======================================== */

function showHome() {

    currentView = "home";
    selectedSurah = null;

    mainContent.innerHTML = originalHomepage;

    updateNavigation("home");
    updateBuddyContext();

    mainContent.scrollTo(0, 0);
    window.scrollTo(0, 0);

}


/* ========================================
   8. DISPLAY ALL 37 SURAHS
======================================== */

function normalizeSurahSearch(value) {
    return String(value).toLowerCase().normalize("NFD")
        .replace(/\p{M}/gu, "")
        .replace(/[^a-z0-9\u0621-\u064a]/g, "");
}

function filterSurahs(query) {
    const raw = String(query).trim().replace(/[٠-٩]/g, c => String(c.charCodeAt(0) - 0x660))
        .replace(/[۰-۹]/g, c => String(c.charCodeAt(0) - 0x6f0));
    const key = normalizeSurahSearch(raw);
    if (!raw) return surahs;
    if (!key) return [];
    return surahs.filter(surah => /^\d+$/.test(key)
        ? String(surah.number).includes(key)
        : [surah.name, surah.arabic].some(name => normalizeSurahSearch(name).includes(key)));
}

function showAllSurahs(mode = "read") {

    directoryMode = Object.hasOwn(modeNames, mode) ? mode : "read";

    currentView = "all";
    selectedSurah = null;

    mainContent.innerHTML = `
        <section class="hero">

            <button type="button"
                    class="back-btn"
                    data-view="home">
                ← Back to Home
            </button>

            <p class="eyebrow">
                JUZ AMMA · 37 SURAHS
            </p>

            <h1>Select a Surah · ${modeNames[directoryMode]}</h1>

            <p class="hero-description">
                Choose any of the 37 Surahs to open ${modeNames[directoryMode]} Mode.
            </p>

        </section>

        <div class="surah-search">
            <label class="sr-only" for="surah-search-input">Search Surahs</label>
            <div class="surah-search-field">
                <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="m16 16 5 5"/></svg>
                <input id="surah-search-input" type="search" autocomplete="off" placeholder="Search by Surah name or number..." />
                <button type="button" id="surah-search-clear" aria-label="Clear search" hidden>×</button>
            </div>
            <p id="surah-search-count" role="status" aria-live="polite"></p>
        </div>
        <p class="reader-notice" id="surah-search-empty" hidden>No Surahs found. Try another name or number.</p>
        <div class="surah-grid" id="all-surah-grid"></div>
    `;

    const grid = document.getElementById("all-surah-grid");

    const input = document.getElementById("surah-search-input");
    const clear = document.getElementById("surah-search-clear");
    const count = document.getElementById("surah-search-count");
    const empty = document.getElementById("surah-search-empty");
    const modeForCards = directoryMode;

    function updateSearch() {
        const matches = filterSurahs(input.value);
        grid.replaceChildren();
        matches.forEach(surah => {
            const card = createSurahCard(surah);
            card.dataset.openMode = modeForCards;
            grid.appendChild(card);
        });
        count.textContent = `Showing ${matches.length} of ${surahs.length} Surahs`;
        empty.hidden = matches.length !== 0;
        clear.hidden = input.value.length === 0;
    }
    input.addEventListener("input", updateSearch);
    clear.addEventListener("click", () => {
        input.value = "";
        updateSearch();
        input.focus();
    });
    input.addEventListener("keydown", event => {
        if (event.key === "Escape" && input.value) {
            event.preventDefault();
            input.value = "";
            updateSearch();
        }
    });
    updateSearch();

    updateNavigation("all");
    updateBuddyContext();

    mainContent.scrollTo(0, 0);
    window.scrollTo(0, 0);

}


/* ========================================
   9. OPEN A SELECTED SURAH
======================================== */

function openSurah(number, mode = "read") {

    const surah = surahs.find(item => item.number === Number(number));

    if (!surah) {
        console.error("Invalid Surah number:", number);
        return;
    }

    selectedSurah = surah;
    currentView = Object.hasOwn(modeNames, mode) ? mode : "read";

    renderSurahPage();

}


/* ========================================
   10. RENDER SURAH PAGE
======================================== */

function renderSurahPage() {

    if (!selectedSurah) {
        showAllSurahs();
        return;
    }

    mainContent.innerHTML = `
        <button type="button"
                class="back-btn"
                data-view="all">
            ← All Surahs
        </button>

        <p class="eyebrow" id="surah-page-label"></p>

        <div class="surah-page-heading">

            <h1 id="selected-surah-name"></h1>

            <span class="surah-title-arabic"
                  id="selected-surah-arabic"
                  lang="ar"
                  dir="rtl">
            </span>

        </div>

        <div class="mode-tabs"
             id="mode-tabs"
             aria-label="Surah learning modes">
        </div>

        <section class="content-panel">

            <h2 id="mode-heading"></h2>

            <p id="mode-description"></p>

        </section>
    `;

    document.getElementById("surah-page-label").textContent =
        `SURAH ${selectedSurah.number} · ${selectedSurah.ayahs} AYAT`;

    document.getElementById("selected-surah-name").textContent =
        selectedSurah.name;

    document.getElementById("selected-surah-arabic").textContent =
        `سورة ${selectedSurah.arabic}`;

    renderModeTabs();
    renderModeContent();

    updateNavigation(currentView);
    updateBuddyContext();

    if (currentView === "read") {
        renderReadingMode(selectedSurah);
    } else if (currentView === "tajwid") {
        renderTajwidMode(selectedSurah);
    } else if (currentView === "stories") {
        renderStoriesMode(selectedSurah);
    } else if (currentView === "feelings") {
        renderFeelingsMode(selectedSurah);
    } else if (currentView === "translation") {
        renderTranslationMode(selectedSurah);
    }

    mainContent.scrollTo(0, 0);
    window.scrollTo(0, 0);

}


/* ========================================
   11. RENDER LEARNING MODE TABS
======================================== */

function renderModeTabs() {

    const tabs = document.getElementById("mode-tabs");

    Object.entries(modeNames).forEach(([mode, label]) => {

        const button = document.createElement("button");

        button.type = "button";
        button.className = "mode-tab";
        button.dataset.mode = mode;
        button.textContent = label;

        const active = currentView === mode;

        button.classList.toggle("active", active);
        button.setAttribute("aria-pressed", String(active));

        tabs.appendChild(button);

    });

}


/* ========================================
   12. RENDER MODE CONTENT
======================================== */

function renderModeContent() {

    const heading = document.getElementById("mode-heading");
    const description = document.getElementById("mode-description");

    const content = {

        read: {
            title: "Read Surah",
            description:
                "The complete Arabic verses will appear here."
        },

        tajwid: {
            title: "Tajwid Learning",
            description:
                "Verified colour-coded Tajwid annotations will appear here."
        },

        stories: {
            title: "Quranic Stories",
            description:
                "Reviewed stories, lessons and verse references will appear here."
        },

        feelings: {
            title: "Feelings and Reflection",
            description:
                "Reviewed emotion-related verse recommendations will appear here."
        },

        translation: {
            title: "Translation",
            description:
                "Approved English and Bahasa Melayu translations will appear here."
        }

    };

    const selectedContent = content[currentView] || content.read;

    heading.textContent = selectedContent.title;
    description.textContent = selectedContent.description;

}


/* ========================================
   13. TOP NAVIGATION
======================================== */

function navigateTo(view) {
    if (view === "home") {
        showHome();
    } else if (view === "all") {
        showAllSurahs(selectedSurah ? currentView : "read");
    } else if (Object.hasOwn(modeNames, view)) {
        showFeaturePage(view);
    }
}

/* Global feature navigation always starts with Surah selection. */
function showFeaturePage(view) {
    if (Object.hasOwn(modeNames, view)) showAllSurahs(view);
}


/* ========================================
   15. HANDLE ALL NAVIGATION CLICKS
======================================== */

document.addEventListener("click", event => {

    const brand = event.target.closest(".brand");

    if (brand) {
        event.preventDefault();
        showHome();
        return;
    }

    const allButton = event.target.closest("#view-all-btn");

    if (allButton) {
        showAllSurahs();
        return;
    }

    const surahButton = event.target.closest("[data-surah]");

    if (surahButton) {
        openSurah(surahButton.dataset.surah, surahButton.dataset.openMode || "read");
        return;
    }

    const modeButton = event.target.closest("[data-mode]");

    if (modeButton && selectedSurah && Object.hasOwn(modeNames, modeButton.dataset.mode)) {
        currentView = modeButton.dataset.mode;
        renderSurahPage();
        return;
    }

    const navigationButton = event.target.closest("[data-view]");

    if (navigationButton) {
        navigateTo(navigationButton.dataset.view);
    }

});


/* ========================================
   16. PREVENT PREMATURE CHAT SUBMISSION
======================================== */

chatForm.addEventListener("submit", event => {
    event.preventDefault();
});


/* ========================================
   17. DEVELOPMENT VERIFICATION
======================================== */

console.log("QuranBuddies frontend loaded.");

console.log("Total Surahs:", surahs.length);

console.log(
    "Total Juz 30 verses:",
    surahs.reduce((total, surah) => total + surah.ayahs, 0)
);

updateNavigation("home");
updateBuddyContext();


/* ========================================
   18. BUDDY CHATBOT ELEMENTS
======================================== */

const chatMessages = document.getElementById("messages");

const sendButton = document.getElementById("send-btn");

const loadingIndicator =
    document.getElementById("loading-indicator");

let isChatLoading = false;

let conversationId =
    "qb-" + Array.from(
        crypto.getRandomValues(new Uint8Array(16)),
        value => value.toString(16).padStart(2, "0")
    ).join("");


/* ========================================
   19. SCROLL CHAT TO LATEST MESSAGE
======================================== */

function scrollChatToBottom() {

    chatMessages.scrollTop =
        chatMessages.scrollHeight;

}


/* ========================================
   20. ENABLE OR DISABLE SEND BUTTON
======================================== */

function updateSendButton() {

    sendButton.disabled =
        isChatLoading ||
        !messageInput.value.trim();

}


/* ========================================
   21. ADD CHAT MESSAGE
======================================== */

function addChatMessage(text, sender = "bot", language = "") {

    const message = document.createElement("div");

    message.classList.add("message");

    if (sender === "user") {

        message.classList.add("user-message");

    } else {

        message.classList.add("bot-message");

    }

    // Display text safely without interpreting HTML.
    message.textContent = text;

    if (language === "ms" || language === "en") {
        message.lang = language;
    }

    chatMessages.appendChild(message);

    scrollChatToBottom();

    return message;

}


/* ========================================
   22. LOADING STATE
======================================== */

function setChatLoading(loading) {

    isChatLoading = loading;

    loadingIndicator.hidden = !loading;

    messageInput.disabled = loading;

    document
        .querySelectorAll(".quick-reply")
        .forEach(button => {
            button.disabled = loading;
        });

    updateSendButton();

    scrollChatToBottom();

}


/* ========================================
   23. RENDER CHATBOT RESPONSE
======================================== */


function renderChatResponse(response) {

    const lang = response.detected_language;

    const isMalay = lang === "ms";

    const message = addChatMessage(
        response.answer,
        "bot",
        lang
    );

    const statusLabels = {
        answered: [
            "Answer provided",
            "Jawapan diberikan"
        ],
        insufficient_evidence: [
            "Insufficient reviewed evidence",
            "Bukti disemak tidak mencukupi"
        ],
        clarification: [
            "Clarification needed",
            "Penjelasan diperlukan"
        ],
        unsupported: [
            "Outside supported scope",
            "Di luar skop disokong"
        ],
        safety_review: [
            "Safety support",
            "Sokongan keselamatan"
        ]
    };

    const labels = statusLabels[
        response.confidence_status
    ] || [
        "Response unavailable",
        "Respons tidak tersedia"
    ];

    const languageLabel =
        lang === "ms" ? "Bahasa Melayu" :
        lang === "en" ? "English" :
        "English / Bahasa Melayu";

    const metadata = document.createElement("div");

    metadata.className = "response-metadata";

    metadata.textContent =
        `${languageLabel} · ${labels[isMalay ? 1 : 0]}`;

    if (response.confidence_status === "safety_review") {
        message.classList.add("safety-message");
    }

    chatMessages.appendChild(metadata);

    if (
        response.confidence_status === "answered" &&
        Array.isArray(response.citation_details) &&
        response.citation_details.length
    ) {

        const sourcePanel = document.createElement("details");

        sourcePanel.className = "chat-sources";

        const heading = document.createElement("summary");

        heading.textContent = isMalay
            ? "Sumber rujukan"
            : "Sources";

        sourcePanel.appendChild(heading);

        const usedSources = new Set();

        for (const source of response.citation_details) {

            if (
                !source ||
                typeof source.source_id !== "string" ||
                !response.citations.includes(source.source_id) ||
                usedSources.has(source.source_id)
            ) {
                continue;
            }

            usedSources.add(source.source_id);

            const entry = document.createElement("div");

            entry.className = "chat-source-entry";

            const title = document.createElement("strong");

            title.textContent =
                source.title || source.source_id;

            entry.appendChild(title);

            if (
                Array.isArray(source.verse_ids) &&
                source.verse_ids.length
            ) {

                const refs = document.createElement("p");

                refs.textContent =
                    `${isMalay ? "Ayat" : "Verses"}: ` +
                    source.verse_ids.join(", ");

                entry.appendChild(refs);

            }

            if (
                typeof source.attribution === "string" &&
                source.attribution.trim()
            ) {

                const attribution = document.createElement("p");

                attribution.textContent = source.attribution;

                entry.appendChild(attribution);

            }

            if (typeof source.url === "string") {

                try {

                    const url = new URL(source.url);

                    if (
                        url.protocol === "https:" ||
                        url.protocol === "http:"
                    ) {

                        const link = document.createElement("a");

                        link.href = url.href;

                        link.target = "_blank";

                        link.rel = "noopener noreferrer";

                        link.textContent = isMalay
                            ? "Buka sumber"
                            : "Open source";

                        entry.appendChild(link);

                    }

                } catch {

                    // Invalid source URLs are not displayed.

                }

            }

            sourcePanel.appendChild(entry);

        }

        if (usedSources.size) {
            chatMessages.appendChild(sourcePanel);
        }

    }

    scrollChatToBottom();

}


/* ========================================
   24. HANDLE MESSAGE SUBMISSION
======================================== */

async function submitBuddyMessage(text) {

    const message = text.trim();

    if (!message || isChatLoading) {
        return;
    }

    addChatMessage(message, "user");

    messageInput.value = "";

    setChatLoading(true);

    try {

        const response = await sendChatRequest(
            message,
            conversationId
        );

        conversationId = response.conversation_id;
        renderChatResponse(response);

    } catch (error) {

        console.error("Buddy request failed:", error);

        const errorMessage = addChatMessage(
            "Unable to load a response. Please try again.\n" +
            "Respons tidak dapat dimuatkan. Sila cuba lagi.",
            "bot"
        );

        errorMessage.classList.add("error-message");

    } finally {

        setChatLoading(false);

        messageInput.focus();

    }

}


/* ========================================
   25. CHAT FORM EVENT
======================================== */

chatForm.addEventListener("submit", event => {

    event.preventDefault();

    submitBuddyMessage(messageInput.value);

});


/* ========================================
   26. INPUT EVENT
======================================== */

messageInput.addEventListener("input", () => {

    updateSendButton();

});


/* ========================================
   27. QUICK REPLY EVENT
======================================== */

document.addEventListener("click", event => {

    const quickReply =
        event.target.closest(".quick-reply");

    if (!quickReply || isChatLoading) {
        return;
    }

    const prompt = quickReply.dataset.prompt;

    if (prompt) {

        submitBuddyMessage(prompt);

    }

});


/* ========================================
   28. INITIAL CHATBOT STATE
======================================== */

buddyStatus.textContent = "API mode";

updateSendButton();

console.log("Buddy chatbot initialized.");


console.log("QuranBuddies production API ready.");
