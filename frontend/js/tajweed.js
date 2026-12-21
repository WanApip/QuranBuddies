"use strict";

// Step 11: rendering only. No religious rule detection.
const QB_TAJWID = { annotations: null, renderId: 0, active: null };

const QB_TAJWID_RULES = {
    "TJR-001": ["Izhar Halqi", "#80CBC4"],
    "TJR-002": ["Idgham with Ghunnah", "#8EE0AD"],
    "TJR-003": ["Idgham without Ghunnah", "#9DD9FF"],
    "TJR-004": ["Iqlab", "#F5CF79"],
    "TJR-005": ["Ikhfa Haqiqi", "#D9B8FF"],
    "TJR-006": ["Ikhfa Shafawi", "#C4B5FD"],
    "TJR-007": ["Ghunnah Mushaddadah", "#F9A8D4"],
    "TJR-008": ["Qalqalah Kubra", "#FFB39F"],
    "TJR-009": ["Natural Madd", "#A5B4FC"],
    "TJR-010": ["Madd Muttasil", "#FDBA74"]
};

function tajwidRule(id) {
    return Object.hasOwn(QB_TAJWID_RULES, id)
        ? QB_TAJWID_RULES[id] : [id, "#f5cf79", "gold"];
}


async function loadTajwidAnnotations(surahNumber) {

    const number = Number(surahNumber);

    if (!Number.isInteger(number) || number < 78 || number > 114) {
        throw new Error("Invalid Juz 30 Surah.");
    }

    const controller = new AbortController();

    const timer = setTimeout(
        () => controller.abort(),
        30000
    );

    try {

        const data = await requestQBFeature(
            `/quran/surahs/${number}/tajweed`,
            {
                cache: "no-store",
                signal: controller.signal
            }
        );

        

        if (
            data.status !== "success" ||
            data.scope !== "Juz 30" ||
            data.surah_no !== number ||
            data.offset_unit !== "utf16" ||
            !Array.isArray(data.annotations) ||
            data.count !== data.annotations.length
        ) {
            throw new Error("Invalid Tajweed API response.");
        }

        return data.annotations.map(annotation => ({

            ...annotation,

            start: annotation.start_offset,

            end: annotation.end_offset,

            phrase: annotation.reviewed_phrase

        }));

    } finally {

        clearTimeout(timer);

    }

}

function tajwidIsTest(verse) {
    return verse.source === "Synthetic frontend test";
}

// Reject malformed or overlapping spans, and never split grapheme clusters.

function tajwidSpans(verse, annotations) {

    const text = verse.arabic_text;

    if (
        typeof text !== "string" ||
        !qbDisplayAllowed(verse, "verse")
    ) {
        return [];
    }

    if (typeof Intl.Segmenter !== "function") {
        return [];
    }

    const boundaries = new Set([0, text.length]);

    for (const part of new Intl.Segmenter(
        "ar",
        {granularity: "grapheme"}
    ).segment(text)) {
        boundaries.add(part.index);
    }

    return annotations.filter(a =>

        a &&
        a.verse_id === verse.verse_id &&
        qbDisplayAllowed(a, "annotation") &&
        a.offset_unit === "utf16" &&
        a.start_inclusive === true &&
        a.end_exclusive === true &&
        a.text_edition === verse.text_edition &&
        a.text_version === verse.text_version &&
        a.verse_text_sha256 === verse.arabic_text_sha256 &&
        /^[a-f0-9]{64}$/i.test(a.verse_text_sha256) &&
        Object.hasOwn(QB_TAJWID_RULES, a.rule_id) &&
        typeof a.source_id === "string" &&
        a.source_id.trim() &&
        Number.isInteger(a.start) &&
        Number.isInteger(a.end) &&
        a.start >= 0 &&
        a.end > a.start &&
        a.end <= text.length &&
        boundaries.has(a.start) &&
        boundaries.has(a.end) &&
        typeof a.phrase === "string" &&
        a.phrase === text.slice(a.start, a.end)

    ).sort(
        (a, b) => a.start - b.start || a.end - b.end
    );

}

function tajwidNode(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

function closeTajwidPopup(restoreFocus = false) {
    const active = QB_TAJWID.active;
    QB_TAJWID.active = null;
    if (!active) return;
    active.popup.hidden = true;
    active.element.classList.remove("tajwid-selected");
    active.element.setAttribute("aria-expanded", "false");
    if (active.panel.isConnected) {
        updateBuddyContext();
        if (restoreFocus) active.element.focus({preventScroll:true});
    }
}

function openTajwidPopup(verse, annotation, element, popup, surah, panel) {
    if (QB_TAJWID.active?.element === element) {
        closeTajwidPopup(true);
        return;
    }
    closeTajwidPopup();
    QB_TAJWID.active = {verse, annotation, element, popup, surah, panel};
    element.classList.add("tajwid-selected");
    element.setAttribute("aria-expanded", "true");
    renderTajwidPopup();
    const test = tajwidIsTest(verse);
    const context = document.getElementById("buddy-context");
    context.hidden = false;
    context.textContent = test ? "Context: UI test only" : `Context: ${surah.name} ${verse.verse_id}`;
    document.getElementById("message-input").placeholder = test ? "UI test only..." : `Ask about ayah ${verse.ayah_no}...`;
}

function renderTajwidPopup() {
    const active = QB_TAJWID.active;
    if (!active || !active.panel.isConnected) return;
    const {verse, annotation:a, element, popup} = active;
    const ms = QB_READER.language === "ms";
    const test = tajwidIsTest(verse);
    const name = test ? "UI test only" : (ms ? a.rule_name_ms : a.rule_name_en) || a.rule_name || tajwidRule(a.rule_id)[0];
    const header = tajwidNode("div", "translation-popup-header");
    const title = tajwidNode("strong", "translation-popup-title", name);
    const close = tajwidNode("button", "translation-close", "×");
    close.type = "button";
    close.setAttribute("aria-label", ms ? "Tutup" : "Close explanation");
    close.onclick = () => closeTajwidPopup(true);
    header.append(title, close);
    const note = tajwidNode("p", "translation-popup-text", (ms ? a.note_ms : a.note_en) || (ms ? a.description_ms : a.description_en) || (ms ? "Nota tidak tersedia." : "Explanation unavailable."));
    note.lang = QB_READER.language;
    const source = tajwidNode("small", "translation-source", test ? "Synthetic frontend test — not a Tajwid rule" : `${verse.verse_id} · ${a.source_id}`);
    popup.replaceChildren(header, note, source);
    const ask = tajwidNode("button", "tajwid-ask", ms ? "Tanya Buddy tentang hukum ini" : "Ask Buddy about this rule");
    ask.type = "button";
    ask.disabled = test;
    ask.onclick = () => {
        const input = document.getElementById("message-input");
        if (input.disabled) return;
        input.value = test ? "UI test only — explain mock highlight." : ms ? `Terangkan hukum Tajwid ${name} pada ${verse.verse_id}.` : `Explain the Tajweed rule ${name} in ${verse.verse_id}.`;
        input.dispatchEvent(new Event("input", {bubbles:true}));
        input.focus({preventScroll:true});
    };


    if (active.availableRules?.length > 1) {

        const choices = tajwidNode(
            "div",
            "tajwid-rule-choices"
        );

        for (const rule of active.availableRules) {

            const label = (
                ms ? rule.rule_name_ms : rule.rule_name_en
            ) || tajwidRule(rule.rule_id)[0];

            const button = tajwidNode(
                "button",
                "reader-language-btn",
                label
            );

            button.type = "button";

            button.classList.toggle(
                "active",
                rule.annotation_id === a.annotation_id
            );

            button.setAttribute(
                "aria-pressed",
                String(rule.annotation_id === a.annotation_id)
            );

            button.onclick = () => {

                active.annotation = rule;

                renderTajwidPopup();

            };

            choices.append(button);

        }

        popup.append(choices);

    }


    popup.append(ask);
    popup.hidden = false;
    positionTranslationPopup(element, popup);
}


function renderTajwidVerse(verse, spans, popup, surah, panel) {

    const item = tajwidNode("div", "tajwid-verse");

    const arabic = tajwidNode("span", "ayah-arabic");

    arabic.lang = "ar";
    arabic.dir = "rtl";

    const text = verse.arabic_text;

    const boundaries = [...new Set([
        0,
        text.length,
        ...spans.flatMap(a => [a.start, a.end])
    ])].sort((a, b) => a - b);

    for (let i = 0; i < boundaries.length - 1; i++) {

        const start = boundaries[i];

        const end = boundaries[i + 1];

        const content = text.slice(start, end);

        const rules = spans.filter(
            a => a.start <= start && a.end >= end
        );

        if (!rules.length) {

            arabic.append(
                document.createTextNode(content)
            );

            continue;

        }

        const mark = tajwidNode(
            "span",
            "tajwid-mark",
            content
        );

        mark.style.setProperty(
            "--rule-color",
            tajwidRule(rules[0].rule_id)[1]
        );

        mark.tabIndex = 0;

        mark.setAttribute("role", "button");

        mark.setAttribute("aria-expanded", "false");

        mark.setAttribute("aria-controls", "tajwid-popup");

        mark.setAttribute(
            "aria-label",
            rules.map(a =>
                a.rule_name_en || tajwidRule(a.rule_id)[0]
            ).join(", ")
        );

        mark.dataset.tooltip =
            QB_READER.language === "ms"
                ? "Klik untuk penerangan"
                : "Click to explain";

        if (rules.length > 1) {

            mark.classList.add("tajwid-overlap");

        }

        mark.addEventListener("click", () => {

            openTajwidPopup(
                verse,
                rules[0],
                mark,
                popup,
                surah,
                panel
            );

            if (
                !QB_TAJWID.active ||
                QB_TAJWID.active.element !== mark
            ) {
                return;
            }

            QB_TAJWID.active.availableRules = rules;

            renderTajwidPopup();

        });

        mark.addEventListener("keydown", event => {

            if (event.key === "Enter" || event.key === " ") {

                event.preventDefault();

                mark.click();

            }

        });

        arabic.append(mark);

    }

    if (arabic.textContent !== text) {

        throw new Error("Arabic rendering integrity failure.");

    }

    const number = tajwidNode(
        "span",
        "ayah-number",
        Number(verse.ayah_no).toLocaleString("ar-EG")
    );

    item.append(arabic, number);

    return item;

}

async function renderTajwidMode(surah) {
        closeTajwidPopup();
        const panel = document.querySelector(".content-panel");
        if (!panel || !surah) return;
        const id = ++QB_TAJWID.renderId;
        panel.classList.add("reader-panel", "tajwid-panel");
        panel.innerHTML = `<div class="reader-toolbar"><p class="reader-instruction">Click highlighted text to learn its rule.</p><div class="reader-language"></div></div><div class="tajwid-legend" aria-label="Rule legend"></div><div class="reader-notice" role="status">Loading verse data…</div><div class="reader-text" lang="ar" dir="rtl"></div><div id="tajwid-popup" class="translation-popup" role="region" aria-label="Tajwid explanation" aria-live="polite" hidden></div>`;
        const notice = panel.querySelector(".reader-notice");
        const popup = panel.querySelector("#tajwid-popup");
        const legend = panel.querySelector(".tajwid-legend");
        const text = panel.querySelector(".reader-text");
        const language = panel.querySelector(".reader-language");
        const refreshLanguage = () => {

        for (const b of language.children) {

            const active =
                b.dataset.language === QB_READER.language;

            b.classList.toggle("active", active);

            b.setAttribute(
                "aria-pressed",
                String(active)
            );

        }

        panel.querySelector(
            ".reader-instruction"
        ).textContent =
            QB_READER.language === "ms"
                ? "Klik teks berwarna untuk mengetahui hukumnya."
                : "Click highlighted text to learn its rule.";

        // Update tooltip language.

        panel.querySelectorAll(".tajwid-mark")
            .forEach(mark => {

                mark.dataset.tooltip =
                    QB_READER.language === "ms"
                        ? "Klik untuk penerangan"
                        : "Click to explain";

            });

    };
    for (const [code,label] of [["en","English"],["ms","Bahasa Melayu"]]) {
        const b = tajwidNode("button","reader-language-btn",label);
        b.type = "button";
        b.dataset.language = code;
        b.onclick = () => {QB_READER.language = code; refreshLanguage(); renderTajwidPopup();};
        language.append(b);
    }
    refreshLanguage();
    try {
        const verses = await loadReaderVerses(surah.number);
        if (id !== QB_TAJWID.renderId || !panel.isConnected) return;
        if (!verses.length) {notice.textContent = "Reviewed Quranic verse data is not available yet."; return;}
        let annotations = [];
        let loadFailed = false;
        try {annotations = await loadTajwidAnnotations(surah.number);} catch(error) {console.error(error); loadFailed = true;}
        if (id !== QB_TAJWID.renderId || !panel.isConnected) return;
        const test = verses.some(tajwidIsTest);
        const rules = new Set();
        let covered = 0;
        for (const verse of verses) {
            if (typeof verse.arabic_text !== "string") continue;
            const spans = tajwidSpans(verse,annotations);
            if (spans.length) covered++;
            spans.forEach(a => rules.add(a.rule_id));
            text.append(renderTajwidVerse(verse,spans,popup,surah,panel));
        }
        for (const rule of rules) {
            const chip = tajwidNode("span","tajwid-legend-chip",`● ${tajwidRule(rule)[0]}`);
            chip.style.setProperty("--rule-color",tajwidRule(rule)[1]);
            legend.append(chip);
        }
        notice.textContent = test ? "UI TEST ONLY — synthetic Arabic text and highlights, not Quranic verses or Tajwid rules." : loadFailed ? "Annotations could not be loaded. Arabic text is displayed without highlights." : covered === 0 ? "No Tajwid highlights are available for this Surah." : `Highlights displayed for ${covered} of ${verses.length} loaded verses (${surah.ayahs} expected). Only selected passages are annotated.`;
    } catch(error) {
        if (id !== QB_TAJWID.renderId || !panel.isConnected) return;
        console.error("Tajwid reader:",error);
        notice.textContent = "Unable to load verse data.";
    }
}

// Global handlers only affect the active Tajwid popup, not the Read mode.
document.addEventListener("click", event => {
    const active = QB_TAJWID.active;
    if (!active) return;
    if (!active.panel.isConnected) { QB_TAJWID.active = null; return; }
    if (!event.target.closest(".tajwid-mark, #tajwid-popup, .reader-language, .buddy-panel")) closeTajwidPopup();
});
document.addEventListener("keydown", event => {
    if (event.key === "Escape" && QB_TAJWID.active) closeTajwidPopup(true);
});
document.getElementById("main-content").addEventListener("scroll", () => closeTajwidPopup(), {passive:true});
window.addEventListener("scroll", () => closeTajwidPopup(), {passive:true});
window.addEventListener("resize", () => closeTajwidPopup());
console.log("Tajwid mode initialized.");
