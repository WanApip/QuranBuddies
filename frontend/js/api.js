"use strict";

/* ========================================
   QURANBUDDIES API CONFIGURATION
======================================== */

const QB_API_CONFIG = {

    baseUrl: "",

    timeout: 150000

};

const QB_FEATURE_CACHE_TTL_MS = 5 * 60 * 1000;
const QB_FEATURE_CACHE_MAX_ENTRIES = 256;
const QB_FEATURE_CACHE = new Map();


/* ========================================
   REAL BACKEND API REQUEST
======================================== */

async function requestBackendChat(payload) {

    const controller = new AbortController();

    const timeoutId = setTimeout(() => {
        controller.abort();
    }, QB_API_CONFIG.timeout);

    try {

        const response = await fetch(
            `${QB_API_CONFIG.baseUrl}/api/chat`,
            {
                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify(payload),

                signal: controller.signal
            }
        );

        if (!response.ok) {
            throw new Error(
                `API error: ${response.status}`
            );
        }

        return await response.json();

    } finally {

        clearTimeout(timeoutId);

    }

}


/* ========================================
   MAIN CHAT API FUNCTION
======================================== */

async function sendChatRequest(message, conversationId) {

    if (
        typeof message !== "string" ||
        !message.trim()
    ) {
        throw new Error("Message cannot be empty.");
    }

    const payload = {
        message: message.trim(),
        conversation_id: conversationId
    };

    const result = await requestBackendChat(payload);

    if (
        !result ||
        typeof result !== "object" ||
        result.status !== "success" ||
        typeof result.answer !== "string" ||
        !result.answer.trim() ||
        typeof result.confidence_status !== "string" ||
        !acceptsProductionResponse(result) ||
        (conversationId !== null && result.conversation_id !== conversationId) ||
        !Array.isArray(result.citations) ||
        !Array.isArray(result.citation_details) ||
        !Array.isArray(result.verses) ||
        !Array.isArray(result.tajweed_annotations)
    ) {
        throw new Error("Invalid API response.");
    }

    return result;

}


function acceptsProductionResponse(data) {
    return Boolean(
        data &&
        typeof data === "object" &&
        data.development !== true &&
        data.production_approved !== false &&
        data.content_status !== "unreviewed"
    );
}

function productionEndpoint(path) {
    if (
        typeof path !== "string" ||
        !/^\/(?:chat|quran\/surahs\/(?:7[89]|[89]\d|10\d|11[0-4])\/(?:verses|tajweed|stories|feelings))$/.test(path)
    ) {
        throw new Error("Unsupported application endpoint.");
    }

    return `${QB_API_CONFIG.baseUrl}/api${path}`;
}

async function requestQBFeature(path, options = {}) {

    const [pathname, query] = path.split("?");

    const endpoint = productionEndpoint(pathname);

    const url = query
        ? `${endpoint}?${query}`
        : endpoint;

    const cached = QB_FEATURE_CACHE.get(url);

    if (cached && cached.expiresAt > Date.now()) {
        return cached.data;
    }

    if (cached) {
        QB_FEATURE_CACHE.delete(url);
    }

    const response = await fetch(url, {
        ...options,
        method: "GET",
        cache: "no-store",
        credentials: "same-origin",
        redirect: "error"
    });

    if (!response.ok) {
        throw new Error("Feature API unavailable.");
    }

    const data = await response.json();

    if (!acceptsProductionResponse(data)) {
        throw new Error("Feature response is not production-approved.");
    }

    if (data.status === "success") {
        if (QB_FEATURE_CACHE.size >= QB_FEATURE_CACHE_MAX_ENTRIES) {
            const oldestUrl = QB_FEATURE_CACHE.keys().next().value;
            QB_FEATURE_CACHE.delete(oldestUrl);
        }

        QB_FEATURE_CACHE.set(url, {
            data,
            expiresAt: Date.now() + QB_FEATURE_CACHE_TTL_MS
        });
    }

    return data;
}

function qbDisplayAllowed(record, kind) {
    if (!record || record.synthetic === true) return false;
    if (record.development === true || record.production_approved === false ||
        record.verified !== true) return false;
    // The public Tajweed serializer already checks rule, verse and source.
    if (kind === "annotation") return record.approved_for_public_display === true;
    return record.source_verified === true &&
        record.content_review_status === "approved" &&
        (kind === "verse" || record.approved_for_public_display === true);
}
