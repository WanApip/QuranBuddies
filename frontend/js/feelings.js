"use strict";

/* D12.8 ? Authorized database-driven Feelings Mode. */

const QB_FEELINGS = {
    emotion: "worry",
    language: "en",
    renderId: 0
};

const QB_EMOTIONS = [
    {id: "worry", en: "Worried", ms: "Bimbang"},
    {id: "sadness", en: "Sad", ms: "Sedih"},
    {id: "fear", en: "Afraid", ms: "Takut"},
    {id: "happiness", en: "Happy", ms: "Gembira"}
];

function feelingText(en, ms) {
    return QB_FEELINGS.language === "ms" ? ms : en;
}

function feelingNonempty(value) {
    return typeof value === "string" &&
        value.trim().length > 0;
}

function feelingNode(tag, cls, text) {

    const el = document.createElement(tag);

    if (cls) el.className = cls;

    if (text !== undefined) el.textContent = text;

    return el;

}

function feelingButton(cls, label, handler) {

    const el = feelingNode("button", cls, label);

    el.type = "button";

    el.addEventListener("click", handler);

    return el;

}

function feelingValidReference(ref) {

    if (
        typeof ref !== "string" ||
        !/^\d+:\d+$/.test(ref)
    ) {
        return false;
    }

    const [number, ayah] = ref.split(":").map(Number);

    const surah = surahs.find(
        item => item.number === number
    );

    return Boolean(
        surah &&
        Number.isInteger(ayah) &&
        ayah >= 1 &&
        ayah <= surah.ayahs &&
        ref === `${number}:${ayah}`
    );

}

function feelingValidateVerse(verse, surah) {

    return Boolean(
        verse &&
        qbDisplayAllowed(verse, "verse") &&
        verse.synthetic !== true &&
        verse.surah_no === surah.number &&
        Number.isInteger(verse.ayah_no) &&
        verse.ayah_no >= 1 &&
        verse.ayah_no <= surah.ayahs &&
        verse.verse_id ===
            `${surah.number}:${verse.ayah_no}` &&
        feelingNonempty(verse.arabic_text) &&
        feelingNonempty(verse.source_id)
    );

}

function feelingValidateMapping(mapping, surah, emotion) {

    if (
        !mapping ||
        mapping.emotion_id !== emotion ||
        !qbDisplayAllowed(mapping, "mapping") ||
        mapping.synthetic === true
    ) {
        return false;
    }

    const required = [
        "mapping_id",
        "title_en",
        "title_ms",
        "explanation_en",
        "explanation_ms",
        "reference_range",
        "source_id"
    ];

    if (!required.every(
        key => feelingNonempty(mapping[key])
    )) {
        return false;
    }

    if (
        !Array.isArray(mapping.verse_ids) ||
        !mapping.verse_ids.length ||
        !mapping.verse_ids.every(feelingValidReference) ||
        new Set(mapping.verse_ids).size !== mapping.verse_ids.length ||
        !Array.isArray(mapping.selected_verse_ids) ||
        !Array.isArray(mapping.verses) ||
        !mapping.verses.length
    ) {
        return false;
    }

    const expected = mapping.verse_ids.filter(
        ref => ref.startsWith(`${surah.number}:`)
    );

    const actual = mapping.verses.map(
        verse => verse?.verse_id
    );

    return (
        expected.length === actual.length &&
        expected.length === mapping.selected_verse_ids.length &&
        new Set(actual).size === actual.length &&
        new Set(mapping.selected_verse_ids).size === expected.length &&
        expected.every(ref => actual.includes(ref)) &&
        expected.every(ref =>
            mapping.selected_verse_ids.includes(ref)
        ) &&
        mapping.verses.every(
            verse => feelingValidateVerse(verse, surah)
        )
    );

}

async function feelingLoad(surah, emotion, signal) {

    const data = await requestQBFeature(
        `/quran/surahs/${surah.number}/feelings?emotion=${encodeURIComponent(emotion)}`,
        {
            cache: "no-store",
            signal
        }
    );

    

    if (
        !data ||
        data.status !== "success" ||
        data.scope !== "Juz 30" ||
        data.surah_no !== surah.number ||
        data.emotion_id !== emotion ||
        !Array.isArray(data.recommendations) ||
        data.count !== data.recommendations.length
    ) {
        throw new Error("Invalid Feelings response.");
    }

    const seen = new Set();

    for (const mapping of data.recommendations) {

        if (
            !feelingValidateMapping(
                mapping, surah, emotion
            ) ||
            seen.has(mapping.mapping_id)
        ) {
            throw new Error("Invalid authorized mapping.");
        }

        seen.add(mapping.mapping_id);

    }

    return data.recommendations;

}

function feelingUpdateBuddy(surah) {

    const emotion = QB_EMOTIONS.find(
        item => item.id === QB_FEELINGS.emotion
    );

    const context =
        document.getElementById("buddy-context");

    const input =
        document.getElementById("message-input");

    if (context) {

        context.hidden = false;

        context.textContent =
            `${feelingText("Feeling", "Perasaan")}: ` +
            `${emotion[QB_FEELINGS.language]} · ` +
            `${surah.name} (${surah.number})`;

    }

    if (input) {

        input.placeholder = feelingText(
            "Tell Buddy how you feel...",
            "Beritahu Buddy perasaan anda..."
        );

    }

}

function feelingCard(mapping, surah) {

    const lang = QB_FEELINGS.language;

    const card = feelingNode(
        "article", "feeling-card"
    );

    card.append(
        feelingNode(
            "h3",
            "feeling-mapping-title",
            mapping[`title_${lang}`]
        )
    );

    for (const verse of mapping.verses) {

        const section = feelingNode(
            "section", "feeling-verse-section"
        );

        section.append(
            feelingNode(
                "p",
                "feeling-reference",
                `${surah.name} ${verse.verse_id}`
            )
        );

        const arabic = feelingNode(
            "p",
            "feeling-arabic",
            verse.arabic_text
        );

        arabic.lang = "ar";
        arabic.dir = "rtl";

        section.append(arabic);

        const translation = feelingNode(
            "p",
            "feeling-translation",
            verse[`translation_${lang}`] ||
                feelingText(
                    "Translation unavailable.",
                    "Terjemahan tidak tersedia."
                )
        );

        translation.lang = lang;

        section.append(translation);

        const arabicSource = verse.arabic_source;

        if (arabicSource) {

            section.append(
                feelingNode(
                    "small",
                    "feeling-source",
                    [
                        feelingText(
                            "Arabic source:",
                            "Sumber teks Arab:"
                        ),
                        arabicSource.title ||
                            arabicSource.source_id,
                        arabicSource.attribution
                    ].filter(Boolean).join(" · ")
                )
            );

        }

        const translationSource =
            verse.translation_sources?.[lang];

        if (translationSource) {

            section.append(
                feelingNode(
                    "small",
                    "feeling-source",
                    [
                        feelingText(
                            "Translation source:",
                            "Sumber terjemahan:"
                        ),
                        translationSource.title ||
                            translationSource.source_id,
                        translationSource.translator,
                        translationSource.attribution
                    ].filter(Boolean).join(" · ")
                )
            );

        }

        card.append(section);

    }

    card.append(
        feelingNode(
            "h4",
            "feeling-reflection-title",
            feelingText("Reflection", "Penghayatan")
        ),
        feelingNode(
            "p",
            "feeling-translation",
            mapping[`explanation_${lang}`]
        ),
        feelingNode(
            "small",
            "feeling-source",
            `${feelingText("Full reference", "Rujukan penuh")}: ` +
            mapping.verse_ids.join(", ")
        )
    );

    const actions = feelingNode(
        "div", "feeling-actions"
    );

    actions.append(
        feelingButton(
            "feeling-read",
            feelingText(
                "Read full Surah",
                "Baca surah penuh"
            ),
            () => openSurah(surah.number, "read")
        )
    );

    card.append(actions);

    card.append(
        feelingNode(
            "small",
            "feeling-source",
            [
                feelingText(
                    "Mapping source:",
                    "Sumber padanan:"
                ),
                mapping.source_title || mapping.source_id,
                mapping.source_attribution
            ].filter(Boolean).join(" · ")
        )
    );

    return card;

}

async function renderFeelingsMode(surah) {

    const root = document.querySelector(
        "#main-content .content-panel"
    );

    if (!root || !surah) return;

    const renderId = ++QB_FEELINGS.renderId;

    if (typeof QB_READER !== "undefined") {

        QB_READER.selectedAyah = null;

        QB_FEELINGS.language =
            QB_READER.language === "ms" ? "ms" : "en";

    }

    const page = feelingNode(
        "section", "feelings-page"
    );

    root.replaceChildren(page);

    const heading = feelingNode(
        "h1", "feelings-title"
    );

    const subtitle = feelingNode(
        "p", "feelings-subtitle"
    );

    const choices = feelingNode(
        "div", "feeling-choices"
    );

    choices.setAttribute("role", "group");
    choices.setAttribute(
        "aria-label",
        "Choose a feeling / Pilih perasaan"
    );

    const languages = feelingNode(
        "div", "reader-language"
    );

    const status = feelingNode(
        "p", "reader-notice"
    );

    status.setAttribute("role", "status");

    const cards = feelingNode(
        "div", "feeling-cards"
    );

    const disclaimer = feelingNode(
        "p", "feeling-disclaimer"
    );

    page.append(
        heading,
        subtitle,
        choices,
        languages,
        status,
        cards,
        disclaimer
    );

    let records = null;
    let failed = false;
    let requestId = 0;
    let controller = null;

    const current = () =>
        page.isConnected &&
        renderId === QB_FEELINGS.renderId;

    function update() {

        if (!current()) return;

        heading.textContent = feelingText(
            "How are you feeling today?",
            "Bagaimanakah perasaan anda hari ini?"
        );

        subtitle.textContent = feelingText(
            "Choose a feeling to find recommendations in this Surah.",
            "Pilih perasaan untuk mencari cadangan dalam surah ini."
        );

        disclaimer.textContent = feelingText(
            "For Quran learning and reflection, not professional counselling or emergency support.",
            "Untuk pembelajaran dan penghayatan al-Quran, bukan kaunseling profesional atau bantuan kecemasan."
        );

        for (const button of choices.children) {

            const emotion = QB_EMOTIONS.find(
                item => item.id === button.dataset.emotion
            );

            button.textContent =
                emotion[QB_FEELINGS.language];

            const active =
                emotion.id === QB_FEELINGS.emotion;

            button.classList.toggle("active", active);

            button.setAttribute(
                "aria-pressed", String(active)
            );

        }

        for (const button of languages.children) {

            const active =
                button.dataset.language === QB_FEELINGS.language;

            button.classList.toggle("active", active);

            button.setAttribute(
                "aria-pressed", String(active)
            );

        }

        feelingUpdateBuddy(surah);

        cards.replaceChildren();

        status.hidden = false;

        if (failed) {

            status.textContent = feelingText(
                "Unable to load recommendations. Please try again.",
                "Cadangan gagal dimuatkan. Sila cuba lagi."
            );

            return;

        }

        if (records === null) {

            status.textContent = feelingText(
                "Loading recommendations...",
                "Memuatkan cadangan..."
            );

            return;

        }

        if (!records.length) {

            status.textContent = feelingText(
                "No recommendations match this feeling in this Surah.",
                "Cadangan belum tersedia untuk perasaan ini dalam surah ini."
            );

            return;

        }

        status.hidden = true;

        for (const mapping of records) {

            cards.append(
                feelingCard(mapping, surah)
            );

        }

    }

    async function reload() {

        if (!current()) return;

        const id = ++requestId;

        if (controller) controller.abort();

        controller = new AbortController();

        const activeController = controller;

        const emotion = QB_FEELINGS.emotion;

        const timer = setTimeout(
            () => activeController.abort(),
            30000
        );

        records = null;

        failed = false;

        update();

        try {

            const result = await feelingLoad(
                surah,
                emotion,
                activeController.signal
            );

            if (!current() || id !== requestId) return;

            records = result;

        } catch (error) {

            if (!current() || id !== requestId) return;

            failed = true;

            console.error("Feelings API error:", error);

        } finally {

            clearTimeout(timer);

            if (current() && id === requestId) {
                update();
            }

        }

    }

    for (const emotion of QB_EMOTIONS) {

        const button = feelingButton(
            "feeling-choice",
            emotion[QB_FEELINGS.language],
            () => {

                QB_FEELINGS.emotion = emotion.id;

                reload();

            }
        );

        button.dataset.emotion = emotion.id;

        choices.append(button);

    }

    for (const [code, label] of [
        ["en", "English"],
        ["ms", "Bahasa Melayu"]
    ]) {

        const button = feelingButton(
            "reader-language-btn",
            label,
            () => {

                QB_FEELINGS.language = code;

                QB_READER.language = code;

                update();

            }
        );

        button.dataset.language = code;

        languages.append(button);

    }

    await reload();

}

console.log("Authorized Feelings Mode initialized.");
