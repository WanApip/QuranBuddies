
"use strict";

/* ========================================
   1. READER STATE
======================================== */

const QB_READER = {
    language: "en",
    selectedAyah: null,
    records: null,
    renderId: 0
};


/* ========================================
   2. LOAD LOCAL VERSE DATA
======================================== */


async function loadReaderVerses(surahNumber) {

    const number = Number(surahNumber);

    const surah = surahs.find(
        item => item.number === number
    );

    if (!surah) {
        throw new Error("Invalid Juz 30 Surah.");
    }

    const controller = new AbortController();

    const timeoutId = setTimeout(
        () => controller.abort(),
        30000
    );

    try {

        const data = await requestQBFeature(
            `/quran/surahs/${number}/verses`,
            {
                cache: "no-store",
                signal: controller.signal
            }
        );

        

        if (
            !data ||
            data.status !== "success" ||
            data.scope !== "Juz 30" ||
            data.surah_no !== number ||
            data.expected_count !== surah.ayahs ||
            !Array.isArray(data.verses) ||
            data.count !== data.verses.length
        ) {
            throw new Error("Invalid Reader response.");
        }

        const seen = new Set();

        const verses = [];

        for (const verse of data.verses) {
            if (
                !verse ||
                verse.verified !== true ||
                verse.source_verified !== true ||
                verse.content_review_status !== "approved" ||
                verse.development === true ||
                verse.production_approved === false ||
                verse.synthetic === true ||
                verse.surah_no !== number ||
                !Number.isInteger(verse.ayah_no) ||
                verse.ayah_no < 1 ||
                verse.ayah_no > surah.ayahs ||
                verse.verse_id !== `${number}:${verse.ayah_no}` ||
                typeof verse.arabic_text !== "string" ||
                !verse.arabic_text.trim() ||
                typeof verse.source_id !== "string" ||
                !verse.source_id.trim() ||
                verse.arabic_source?.source_id !== verse.source_id ||
                seen.has(verse.verse_id)
            ) {
                throw new Error("Invalid authorized verse record.");
            }

            seen.add(verse.verse_id);
            verses.push(verse);
        }

        return verses.sort(
            (a, b) => a.ayah_no - b.ayah_no
        );

    } finally {

        clearTimeout(timeoutId);

    }

}


/* ========================================
   3. GET SELECTED TRANSLATION
======================================== */

function getReaderTranslation(verse) {

    if (QB_READER.language === "ms") {

        return verse.translation_ms ||
            "Terjemahan tidak tersedia.";

    }

    return verse.translation_en ||
        "Translation unavailable.";

}


/* ========================================
   4. GET TOOLTIP TEXT
======================================== */

function getReaderTooltip() {

    return QB_READER.language === "ms"
        ? "Klik untuk terjemahan"
        : "Click to translate";

}


/* ========================================
   5. POSITION FLOATING TRANSLATION
======================================== */

function positionTranslationPopup(element, popup) {

    if (!element || popup.hidden) {
        return;
    }

    const rect = element.getBoundingClientRect();

    const gap = 10;
    const margin = 12;

    const viewportWidth = window.innerWidth;
    const viewportHeight = window.innerHeight;

    const mainRect = document
        .getElementById("main-content")
        .getBoundingClientRect();

    const leftBoundary = Math.max(
        margin,
        mainRect.left + margin
    );

    const rightBoundary = Math.min(
        viewportWidth - margin,
        mainRect.right - margin
    );

    const availableWidth = Math.max(
        100,
        rightBoundary - leftBoundary
    );

    popup.style.maxWidth = `${availableWidth}px`;
    popup.style.maxHeight = "45vh";

    const popupWidth = popup.offsetWidth;
    const popupHeight = popup.offsetHeight;

    let left = rect.right - popupWidth;
    let top = rect.bottom + gap;

    // Keep popup within the left reading area.

    left = Math.max(
        leftBoundary,
        Math.min(
            left,
            rightBoundary - popupWidth
        )
    );

    // Display above the ayah if there
    // is insufficient space below.

    if (top + popupHeight > viewportHeight - margin) {

        top = rect.top - popupHeight - gap;

    }

    // Keep popup inside the visible screen.

    top = Math.max(
        margin,
        Math.min(
            top,
            viewportHeight - popupHeight - margin
        )
    );

    popup.style.left = `${left}px`;
    popup.style.top = `${top}px`;

}


/* ========================================
   6. CLOSE TRANSLATION AND CLEAR SELECTION
======================================== */

function closeReaderTranslation(surah, popup) {

    QB_READER.selectedAyah = null;

    if (popup) {
        popup.hidden = true;
    }

    document.querySelectorAll(".ayah-item")
        .forEach(item => {

            item.classList.remove("selected");

            item.setAttribute(
                "aria-pressed",
                "false"
            );

        });

    const context =
        document.getElementById("buddy-context");

    const input =
        document.getElementById("message-input");

    if (surah) {

        context.hidden = false;

        context.textContent =
            `Context: ${surah.name} (${surah.number})`;

        input.placeholder =
            `Ask about ${surah.name}...`;

    }

}


/* ========================================
   7. CREATE TRANSLATION POPUP
======================================== */

function showVerseTranslation(
    verse,
    popup,
    element,
    surah
) {

    popup.replaceChildren();

    const header = document.createElement("div");

    header.className =
        "translation-popup-header";

    const heading =
        document.createElement("strong");

    heading.className =
        "translation-popup-title";

    const isTest =
        verse.source === "Synthetic frontend test";

    const label =
        QB_READER.language === "ms"
            ? "Terjemahan"
            : "Translation";

    heading.textContent = isTest
        ? `UI Test · ${label}`
        : `${verse.verse_id} · ${label}`;


    // Close button.

    const closeButton =
        document.createElement("button");

    closeButton.type = "button";

    closeButton.className =
        "translation-close";

    closeButton.textContent = "×";

    closeButton.setAttribute(
        "aria-label",
        QB_READER.language === "ms"
            ? "Tutup terjemahan"
            : "Close translation"
    );

    closeButton.addEventListener("click", () => {

        closeReaderTranslation(surah, popup);

        element.focus({
            preventScroll: true
        });

    });

    header.append(heading, closeButton);


    // Translation text.

    const text = document.createElement("p");

    text.className =
        "translation-popup-text";

    text.lang = QB_READER.language;

    text.textContent =
        getReaderTranslation(verse);

    popup.append(header, text);


    // Source information.

    const translationSource =
        verse.translation_sources?.[QB_READER.language];

    if (translationSource) {

        const source = document.createElement("small");

        source.className = "translation-source";

        source.textContent = [
            QB_READER.language === "ms" ? "Sumber:" : "Source:",
            translationSource.title || translationSource.source_id,
            translationSource.translator,
            translationSource.attribution
        ].filter(Boolean).join(" ? ");

        popup.appendChild(source);

    }

    popup.hidden = false;

    positionTranslationPopup(
        element,
        popup
    );

}


/* ========================================
   8. SELECT OR UNSELECT AN AYAH
======================================== */

function selectReaderAyah(
    verse,
    element,
    popup,
    surah
) {

    const alreadySelected =
        QB_READER.selectedAyah?.verse_id ===
        verse.verse_id;


    // Click same ayah again to close.

    if (alreadySelected) {

        closeReaderTranslation(
            surah,
            popup
        );

        return;

    }


    // Remove previous selections.

    document.querySelectorAll(".ayah-item")
        .forEach(item => {

            item.classList.remove("selected");

            item.setAttribute(
                "aria-pressed",
                "false"
            );

        });


    // Select new ayah.

    QB_READER.selectedAyah = verse;

    element.classList.add("selected");

    element.setAttribute(
        "aria-pressed",
        "true"
    );


    // Show translation only when clicked.

    showVerseTranslation(
        verse,
        popup,
        element,
        surah
    );


    // Update Buddy context.

    const context =
        document.getElementById("buddy-context");

    const input =
        document.getElementById("message-input");

    context.hidden = false;

    context.textContent =
        `Context: ${surah.name} ${verse.verse_id}`;

    input.placeholder =
        `Ask about ayah ${verse.ayah_no}...`;

}


/* ========================================
   9. CREATE INDIVIDUAL AYAH
======================================== */

function createReaderAyah(verse, popup, surah) {

    const button =
        document.createElement("button");

    button.type = "button";

    button.className = "ayah-item";

    button.dataset.verseId =
        verse.verse_id;

    button.dataset.tooltip =
        getReaderTooltip();

    button.setAttribute(
        "aria-pressed",
        "false"
    );

    button.setAttribute(
        "aria-label",
        verse.source === "Synthetic frontend test"
            ? "Synthetic Arabic test text. Not a Quranic verse."
            : `Ayah ${verse.verse_id}`
    );


    // Original Arabic text.

    const arabic =
        document.createElement("span");

    arabic.className = "ayah-arabic";

    arabic.lang = "ar";

    arabic.dir = "rtl";

    // Preserve Arabic text exactly as provided.

    arabic.textContent = verse.arabic_text;


    // Ayah number.

    const number =
        document.createElement("span");

    number.className = "ayah-number";

    number.textContent =
        Number(verse.ayah_no)
            .toLocaleString("ar-EG");

    button.append(arabic, number);


    // Translation opens only on click or tap.

    button.addEventListener("click", () => {

        selectReaderAyah(
            verse,
            button,
            popup,
            surah
        );

    });

    return button;

}


/* ========================================
   10. READER LANGUAGE BUTTONS
======================================== */

function createReaderLanguageButtons(
    popup,
    surah
) {

    const container =
        document.createElement("div");

    container.className =
        "reader-language";

    const languages = [
        {
            code: "en",
            label: "English"
        },
        {
            code: "ms",
            label: "Bahasa Melayu"
        }
    ];

    languages.forEach(language => {

        const button =
            document.createElement("button");

        button.type = "button";

        button.className =
            "reader-language-btn";

        button.textContent =
            language.label;

        button.dataset.language =
            language.code;

        const active =
            QB_READER.language === language.code;

        button.classList.toggle(
            "active",
            active
        );

        button.setAttribute(
            "aria-pressed",
            String(active)
        );


        button.addEventListener("click", () => {

            QB_READER.language = language.code;


            // Update active language button.

            container.querySelectorAll("button")
                .forEach(item => {

                    const selected =
                        item.dataset.language ===
                        language.code;

                    item.classList.toggle(
                        "active",
                        selected
                    );

                    item.setAttribute(
                        "aria-pressed",
                        String(selected)
                    );

                });


            // Update all hover tooltips.

            document.querySelectorAll(".ayah-item")
                .forEach(item => {

                    item.dataset.tooltip =
                        getReaderTooltip();

                });


            // Update instruction language.

            const instruction =
                document.querySelector(
                    ".reader-instruction"
                );

            if (instruction) {

                instruction.textContent =
                    QB_READER.language === "ms"
                        ? "Klik atau sentuh ayat untuk melihat terjemahan."
                        : "Click or tap any ayah to see its translation.";

            }


            // Update currently opened translation.

            if (QB_READER.selectedAyah) {

                const selectedElement =
                    document.querySelector(
                        ".ayah-item.selected"
                    );

                if (selectedElement) {

                    showVerseTranslation(
                        QB_READER.selectedAyah,
                        popup,
                        selectedElement,
                        surah
                    );

                }

            }

        });

        container.appendChild(button);

    });

    return container;

}


/* ========================================
   11. RENDER FULL SURAH READER
======================================== */

async function renderReadingMode(surah) {

    const panel =
        document.querySelector(".content-panel");

    if (!panel || !surah) {
        return;
    }

    const renderId =
        ++QB_READER.renderId;

    QB_READER.selectedAyah = null;

    panel.classList.add("reader-panel");

    panel.innerHTML = `

        <div class="reader-toolbar">

            <p class="reader-instruction">
                Click or tap any ayah
                to see its translation.
            </p>

            <div id="reader-language-controls"></div>

        </div>

        <div id="reader-loading"
             class="reader-notice"
             role="status">

            Loading Quranic verses...

        </div>

        <div id="reader-text"
             class="reader-text"
             lang="ar"
             dir="rtl">
        </div>

        <div id="reader-translation"
             class="translation-popup"
             role="region"
             aria-label="Verse translation"
             aria-live="polite"
             hidden>
        </div>

    `;

    const readerText =
        panel.querySelector("#reader-text");

    const loading =
        panel.querySelector("#reader-loading");

    const popup =
        panel.querySelector("#reader-translation");

    const languageControls =
        panel.querySelector(
            "#reader-language-controls"
        );


    // Create language buttons.

    languageControls.appendChild(
        createReaderLanguageButtons(
            popup,
            surah
        )
    );


    // Set initial instruction language.

    panel.querySelector(
        ".reader-instruction"
    ).textContent =
        QB_READER.language === "ms"
            ? "Klik atau sentuh ayat untuk melihat terjemahan."
            : "Click or tap any ayah to see its translation.";


    // Load verse data.

    try {

        const verses =
            await loadReaderVerses(
                surah.number
            );


        // Ignore outdated rendering requests.

        if (
            renderId !== QB_READER.renderId ||
            !panel.isConnected
        ) {
            return;
        }


        // Empty dataset.

        if (verses.length === 0) {

            loading.textContent =
                "Reviewed Quranic verse data is " +
                "not available for this Surah yet.";

            return;

        }

        loading.hidden = true;


        // Render available verses.

        verses.forEach(verse => {

            const ayah =
                createReaderAyah(
                    verse,
                    popup,
                    surah
                );

            readerText.appendChild(ayah);

        });


        // Display synthetic test warning.

        if (verses.some(verse =>
            verse.source === "Synthetic frontend test"
        )) {

            loading.hidden = false;

            loading.textContent =
                "Frontend test mode — synthetic Arabic " +
                "text only. Not Quranic verses.";

        } else if (verses.length !== surah.ayahs) {

            loading.hidden = false;

            loading.textContent =
                `Available verses: ${verses.length}` +
                ` of ${surah.ayahs}. ` +
                "The dataset is incomplete.";

        }

    } catch (error) {

        if (
            renderId !== QB_READER.renderId ||
            !panel.isConnected
        ) {
            return;
        }

        console.error(
            "Surah reader error:",
            error
        );

        loading.hidden = false;

        loading.textContent =
            "Unable to load verse data. " +
            "Please try again.";

    }

}


/* ========================================
   12. CLOSE POPUP ON OUTSIDE CLICK
======================================== */

document.addEventListener("click", event => {

    const popup =
        document.getElementById(
            "reader-translation"
        );

    if (
        !popup ||
        popup.hidden ||
        !selectedSurah
    ) {
        return;
    }

    const insideAyah =
        event.target.closest(".ayah-item");

    const insidePopup =
        event.target.closest(
            ".translation-popup"
        );

    const languageButton =
        event.target.closest(
            ".reader-language-btn"
        );

    const insideBuddy =
        event.target.closest(
            ".buddy-panel"
        );


    // Keep selected ayah when using Buddy.

    if (
        !insideAyah &&
        !insidePopup &&
        !languageButton &&
        !insideBuddy
    ) {

        closeReaderTranslation(
            selectedSurah,
            popup
        );

    }

});


/* ========================================
   13. CLOSE POPUP USING ESCAPE
======================================== */

document.addEventListener("keydown", event => {

    if (event.key !== "Escape") {
        return;
    }

    const popup =
        document.getElementById(
            "reader-translation"
        );

    if (
        popup &&
        !popup.hidden &&
        selectedSurah
    ) {

        const selectedElement =
            document.querySelector(
                ".ayah-item.selected"
            );

        closeReaderTranslation(
            selectedSurah,
            popup
        );

        selectedElement?.focus({
            preventScroll: true
        });

    }

});


/* ========================================
   14. CLOSE POPUP WHEN SCROLLING
======================================== */

function closePopupOnReaderScroll() {

    const popup =
        document.getElementById(
            "reader-translation"
        );

    if (
        popup &&
        !popup.hidden &&
        selectedSurah
    ) {

        closeReaderTranslation(
            selectedSurah,
            popup
        );

    }

}

document.getElementById("main-content")
    .addEventListener(
        "scroll",
        closePopupOnReaderScroll,
        { passive: true }
    );

window.addEventListener(
    "scroll",
    closePopupOnReaderScroll,
    { passive: true }
);

window.addEventListener(
    "resize",
    closePopupOnReaderScroll
);


/* ========================================
   15. INITIALIZATION
======================================== */

console.log("Surah reader initialized.");

console.log("Click-to-translate mode enabled.");
