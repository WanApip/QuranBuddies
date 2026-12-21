"use strict";

/* Stories Mode: local reviewed data adapter; no generated religious content. */
const QB_STORIES = { records: null, renderId: 0, active: null };
function storyNode(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
}
function storyIsTest(record) { return record.synthetic === true && record.source_id === "synthetic-test"; }

function storyAllowed(record, surahNumber) {

    if (
        !record ||
        typeof record !== "object" ||
        record.synthetic === true ||
        !qbDisplayAllowed(record, "story") ||
        record.surah_no !== Number(surahNumber)
    ) {
        return false;
    }

    const required = [
        "story_id",
        "title_en",
        "title_ms",
        "what_happened_en",
        "what_happened_ms",
        "lesson_en",
        "lesson_ms",
        "reference_en",
        "reference_ms",
        "source_id"
    ];

    return required.every(
        key =>
            typeof record[key] === "string" &&
            record[key].trim()
    ) &&
        Array.isArray(record.verse_ids) &&
        record.verse_ids.length > 0 &&
        record.verse_ids.every(ref => {

            if (typeof ref !== "string") return false;

            if (!/^\d+:\d+$/.test(ref)) return false;

            const [number, ayah] = ref.split(":").map(Number);

            const item = surahs.find(
                s => s.number === number
            );

            return item &&
                ayah >= 1 &&
                ayah <= item.ayahs;

        }) &&
        record.verse_ids.some(
            ref => ref.startsWith(`${surahNumber}:`)
        );

}


async function loadStoryRecords(surahNumber) {

    const controller = new AbortController();

    const timer = setTimeout(
        () => controller.abort(),
        30000
    );

    try {

        const data = await requestQBFeature(
            `/quran/surahs/${surahNumber}/stories`,
            {
                cache: "no-store",
                signal: controller.signal
            }
        );

        

        if (
            data.status !== "success" ||
            data.scope !== "Juz 30" ||
            data.surah_no !== Number(surahNumber) ||
            !Array.isArray(data.stories) ||
            data.count !== data.stories.length
        ) {
            throw new Error("Invalid Stories API response.");
        }

        const seen = new Set();

        for (const story of data.stories) {

            if (
                !storyAllowed(story, surahNumber) ||
                seen.has(story.story_id)
            ) {
                throw new Error("Invalid authorized story.");
            }

            seen.add(story.story_id);

        }

        return data.stories;

    } finally {

        clearTimeout(timer);

    }

}

function storyText(en, ms) { return QB_READER.language === "ms" ? ms : en; }
function storyField(record, key) {
    const value = record?.[`${key}_${QB_READER.language}`];
    return typeof value === "string" && value.trim() ? value : storyText("Reviewed content not available yet.", "Kandungan disemak belum tersedia.");
}
function storyBuddyContext(surah, topic, record) {
    const context = document.getElementById("buddy-context");
    const input = document.getElementById("message-input");
    if (context) {
        context.hidden = false;
        context.textContent = record && storyIsTest(record) ? "Context: UI test only" : topic ? `Story: ${storyText(topic.en,topic.ms)}` : `Context: ${surah.name} (${surah.number})`;
    }
    if (input) input.placeholder = storyText("Ask about this story...", "Tanya tentang kisah ini...");
}
function storyFillBuddy(record, topic) {
    const input = document.getElementById("message-input");
    if (!input || !record || !topic) return;
    input.value = storyIsTest(record) ? "UI test only — explain mock story card." : storyText(`Explain ${topic.en} in Surah ${topic.surah} simply, with sources.`, `Terangkan ${topic.ms} dalam surah ${topic.surah} secara ringkas, berserta sumber.`);
    input.dispatchEvent(new Event("input", {bubbles:true}));
    input.focus({preventScroll:true});
}

function refreshStoryLanguage(state) {

    const {panel, topic, record} = state;

    panel.querySelectorAll(
        ".story-language button"
    ).forEach(button => {

        const active =
            button.dataset.language === QB_READER.language;

        button.classList.toggle("active", active);

        button.setAttribute(
            "aria-pressed", String(active)
        );

    });

    const topics = panel.querySelector(".story-topics");

    topics.replaceChildren();

    if (state.loading) {

        topics.append(
            storyNode(
                "p",
                "story-source",
                storyText(
                    "Loading stories...",
                    "Memuatkan kisah..."
                )
            )
        );

    } else if (!state.failed && !state.records.length) {

        topics.append(
            storyNode(
                "p",
                "story-source",
                storyText(
                    "No specific stories are available for this Surah.",
                    "Tiada kisah khusus tersedia untuk surah ini."
                )
            )
        );

    }

    for (const item of state.records) {

        const button = storyNode(
            "button",
            "story-topic feature-btn",
            item[`title_${QB_READER.language}`]
        );

        button.type = "button";

        const active =
            item.story_id === record?.story_id;

        button.classList.toggle("active", active);

        button.setAttribute(
            "aria-pressed", String(active)
        );

        button.onclick = () => {
            state.record = item;

            state.topic = {
                id: item.story_id,
                surah: state.surah.number,
                en: item.title_en,
                ms: item.title_ms
            };

            refreshStoryLanguage(state);

        };

        topics.append(button);

    }

    const cards = panel.querySelector(".story-cards");

    cards.replaceChildren();

    for (const [key, en, ms] of record ? [

        ["what_happened", "What happened", "Apa yang berlaku"],
        ["lesson", "Lesson", "Pengajaran"],
        ["reference", "Where it appears", "Rujukan ayat"]

    ] : []) {

        const card = storyNode(
            "article", "story-card"
        );

        card.append(
            storyNode("h3", "", storyText(en, ms)),
            storyNode("p", "", storyField(record, key))
        );

        cards.append(card);

    }

    const meta = panel.querySelector(".story-status");

    meta.textContent = state.failed
        ? storyText(
            "Unable to load stories.",
            "Kisah gagal dimuatkan."
        )
        : record
            ? [
                record.source_title || record.source_id,
                record.source_attribution
            ].filter(Boolean).join(" · ")
            : "";
    meta.hidden = !meta.textContent;

    const ask = panel.querySelector(".story-ask");

    ask.textContent = storyText(
        "Ask Buddy about this story",
        "Tanya Buddy tentang kisah ini"
    );

    ask.disabled = !record || !topic;
    ask.hidden = !record || !topic;
    panel.querySelector(".story-language").hidden =
        !state.records.length;

    storyBuddyContext(state.surah, topic, record);

}



async function renderStoriesMode(surah) {

    const panel = document.querySelector(".content-panel");

    if (!panel || !surah) return;

    const id = ++QB_STORIES.renderId;

    panel.classList.add("story-panel");

    panel.innerHTML = `
        <div class="story-topics"></div>
        <div class="reader-language story-language"></div>
        <div class="story-cards"></div>
        <p class="story-source story-status" role="status"></p>
        <button type="button" class="story-ask feature-btn" disabled>
            Ask Buddy about this story
        </button>
    `;

    const state = {
        panel,
        surah,
        topic: null,
        record: null,
        records: [],
        loading: true,
        failed: false
    };

    QB_STORIES.active = state;

    const current = () =>
        id === QB_STORIES.renderId &&
        panel.isConnected;

    for (const [language, label] of [

        ["en", "English"],
        ["ms", "Bahasa Melayu"]

    ]) {

        const button = storyNode(
            "button",
            "reader-language-btn",
            label
        );

        button.type = "button";

        button.dataset.language = language;

        button.onclick = () => {

            QB_READER.language = language;

            refreshStoryLanguage(state);

        };

        panel.querySelector(
            ".story-language"
        ).append(button);

    }

    panel.querySelector(".story-ask").onclick = () =>
        storyFillBuddy(state.record, state.topic);

    refreshStoryLanguage(state);

    try {
        state.records = await loadStoryRecords(surah.number);
        if (!current()) return;

        state.record = state.records[0] || null;

        if (state.record) {

            state.topic = {
                id: state.record.story_id,
                surah: surah.number,
                en: state.record.title_en,
                ms: state.record.title_ms
            };

        }

    } catch (error) {
        if (!current()) return;
        console.error("Stories mode:", error);
        state.failed = true;
    }

    state.loading = false;

    refreshStoryLanguage(state);

}
console.log("Stories mode initialized.");
