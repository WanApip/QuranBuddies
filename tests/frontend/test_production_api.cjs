"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { test } = require("node:test");

test("feature requests use production API paths and reuse cached data", async () => {
    const calls = [];
    const sandbox = vm.createContext({
        fetch: async (url, options) => {
            calls.push({ url, options });
            return {
                ok: true,
                json: async () => ({ status: "success" })
            };
        }
    });

    vm.runInContext(
        fs.readFileSync("frontend/js/api.js", "utf8"),
        sandbox
    );

    const first = await vm.runInContext(
        `requestQBFeature("/quran/surahs/78/verses?language=en")`,
        sandbox
    );
    const second = await vm.runInContext(
        `requestQBFeature("/quran/surahs/78/verses?language=en")`,
        sandbox
    );

    assert.equal(calls.length, 1);
    assert.equal(first.status, "success");
    assert.equal(second.status, "success");
    assert.equal(
        calls[0].url,
        "/api/quran/surahs/78/verses?language=en"
    );
    assert.equal(calls[0].options.method, "GET");
    assert.equal(calls[0].options.cache, "no-store");
    assert.equal(calls[0].options.credentials, "same-origin");
    assert.equal(calls[0].options.redirect, "error");
});

test("feature cache keeps query-specific results separate", async () => {
    const calls = [];
    const sandbox = vm.createContext({
        fetch: async (url) => {
            calls.push(url);
            return {
                ok: true,
                json: async () => ({ status: "success" })
            };
        }
    });

    vm.runInContext(
        fs.readFileSync("frontend/js/api.js", "utf8"),
        sandbox
    );

    await vm.runInContext(
        `requestQBFeature("/quran/surahs/78/feelings?emotion=worry")`,
        sandbox
    );
    await vm.runInContext(
        `requestQBFeature("/quran/surahs/78/feelings?emotion=sadness")`,
        sandbox
    );

    assert.deepEqual(calls, [
        "/api/quran/surahs/78/feelings?emotion=worry",
        "/api/quran/surahs/78/feelings?emotion=sadness"
    ]);
});
