"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { test } = require("node:test");

function element() {
    return {
        children: [],
        dataset: {},
        hidden: false,
        isConnected: true,
        classList: {
            add() {},
            toggle() {}
        },
        append(...children) {
            this.children.push(...children);
        },
        replaceChildren(...children) {
            this.children = children;
        },
        setAttribute() {},
        querySelectorAll() {
            return [];
        }
    };
}

test("Stories mode shows the empty state without loading Surah verses", async () => {
    const panel = element();
    const children = {
        ".story-topics": element(),
        ".story-language": element(),
        ".story-cards": element(),
        ".story-status": element(),
        ".story-ask": element()
    };
    panel.querySelector = selector => children[selector];

    const buddyContext = element();
    const messageInput = element();
    const sandbox = vm.createContext({
        console: { log() {}, error() {} },
        document: {
            querySelector: () => panel,
            createElement: element,
            getElementById: id =>
                id === "buddy-context" ? buddyContext : messageInput
        },
        QB_READER: { language: "en" },
        surahs: [{ number: 78, name: "An-Naba", ayahs: 40 }],
        qbDisplayAllowed: () => true
    });

    vm.runInContext(
        fs.readFileSync("frontend/js/stories.js", "utf8"),
        sandbox
    );

    let verseLoads = 0;
    sandbox.loadReaderVerses = async () => {
        verseLoads += 1;
        throw new Error("Stories mode should not load Surah verses.");
    };
    sandbox.loadStoryRecords = async () => [];

    await sandbox.renderStoriesMode({
        number: 78,
        name: "An-Naba",
        ayahs: 40
    });

    assert.equal(verseLoads, 0);
    assert.equal(panel.innerHTML.includes("story-verse-box"), false);
    assert.equal(
        children[".story-topics"].children[0].textContent,
        "No specific stories are available for this Surah."
    );
    assert.equal(children[".story-language"].hidden, true);
    assert.equal(children[".story-ask"].hidden, true);
});
