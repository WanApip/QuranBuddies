"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { test } = require("node:test");

const sandbox = vm.createContext({
    console: {
        log() {},
        error() {}
    }
});

vm.runInContext(
    fs.readFileSync(
        "frontend/js/translation.js",
        "utf8"
    ),
    sandbox
);

const surah = {
    number: 78,
    ayahs: 40
};

function fixture() {

    return {
        verse_id: "78:1",
        surah_no: 78,
        ayah_no: 1,
        arabic_text: "Synthetic test text.",
        verified: true,
        source_verified: true,
        content_review_status: "approved",
        source_id: "TEST-AR",
        source: "Synthetic authorized fixture",
        arabic_source: {
            source_id: "TEST-AR"
        },
        translation_en: "Synthetic English translation.",
        translation_ms: "Terjemahan sintetik.",
        translation_sources: {
            en: {
                source_id: "TEST-EN"
            },
            ms: {
                source_id: "TEST-MS"
            }
        }
    };

}

function rows(records) {

    sandbox.records = records;
    sandbox.surah = surah;

    return JSON.parse(
        vm.runInContext(
            "JSON.stringify(qtRows(records, surah))",
            sandbox
        )
    );

}

test("Authorized bilingual fixture accepted", () => {

    const result = rows([fixture()]);

    assert.equal(result.length, 1);

    assert.equal(
        result[0].translation_en,
        "Synthetic English translation."
    );

    assert.equal(
        result[0].translation_ms,
        "Terjemahan sintetik."
    );

});

const invalid = [
    ["verified", false],
    ["verified", undefined],
    ["verified", 1],
    ["source_verified", false],
    ["content_review_status", "pending"],
    ["synthetic", true],
    ["verse_id", "ui-test-78-1"],
    ["verse_id", "79:1"],
    ["surah_no", 79],
    ["ayah_no", 0],
    ["ayah_no", 41],
    ["arabic_text", ""],
    ["source_id", ""],
    ["arabic_source", null],
    ["arabic_source", {source_id: "WRONG"}],
    ["source", "Synthetic frontend test"]
];

for (const [field, value] of invalid) {

    test(`Reject invalid ${field}: ${JSON.stringify(value)}`, () => {

        const verse = fixture();

        verse[field] = value;

        assert.equal(rows([verse]).length, 0);

    });

}

test("Empty dataset remains empty", () => {

    assert.deepEqual(rows([]), []);

});

test("Duplicate ayah records excluded", () => {

    assert.deepEqual(
        rows([fixture(), fixture()]),
        []
    );

});

test("Missing English attribution excludes English only", () => {

    const verse = fixture();

    delete verse.translation_sources.en;

    const result = rows([verse])[0];

    assert.equal(result.translation_en, null);

    assert.equal(
        result.translation_ms,
        "Terjemahan sintetik."
    );

});

test("Missing Malay attribution excludes Malay only", () => {

    const verse = fixture();

    delete verse.translation_sources.ms;

    const result = rows([verse])[0];

    assert.equal(result.translation_ms, null);

    assert.equal(
        result.translation_en,
        "Synthetic English translation."
    );

});

test("Missing translations do not remove authorized Arabic", () => {

    const verse = fixture();

    verse.translation_en = null;
    verse.translation_ms = null;

    const result = rows([verse]);

    assert.equal(result.length, 1);

    assert.equal(result[0].translation_en, null);
    assert.equal(result[0].translation_ms, null);

});

test("Rows preserve numeric ayah order", () => {

    const first = fixture();

    const second = fixture();

    second.verse_id = "78:2";
    second.ayah_no = 2;

    assert.deepEqual(
        rows([second, first]).map(v => v.ayah_no),
        [1, 2]
    );

});
