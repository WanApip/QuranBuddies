"""QuranBuddies Flask API.

Run from the project root:
    python -m backend.app

The existing health endpoints are preserved. Quran search defaults to the
verified ChromaDB collection.
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory, abort
from flask_cors import CORS

# Ensure project-root imports work whether launched as
# `python backend/app.py` or `python -m backend.app`.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.db import get_db_connection  # noqa: E402
from backend.chat_routes import register_chat_routes  # noqa: E402

app = Flask(__name__)
CORS(app)

register_chat_routes(app)

from backend.reader_routes import create_reader_blueprint

app.register_blueprint(create_reader_blueprint())

from backend.tajweed_routes import create_tajweed_blueprint

app.register_blueprint(create_tajweed_blueprint())

from backend.story_routes import create_story_blueprint

app.register_blueprint(create_story_blueprint())

from backend.feelings_routes import create_feelings_blueprint

app.register_blueprint(create_feelings_blueprint())

SUPPORTED_LANGUAGES = {"all", "ar", "en", "ms"}
MAX_TOP_K = 10
MAX_QUERY_LENGTH = 500


@lru_cache(maxsize=1)
def get_quran_retriever():
    """Load each retriever/model once per Flask process."""
    from ai_engine.chroma_retriever import ChromaRetriever
    return ChromaRetriever()


def _validate_search_payload(payload):
    if not isinstance(payload, dict):
        return None, (jsonify({
            "status": "error",
            "message": "Request body must be a JSON object."
        }), 400)

    query = payload.get("query")
    if not isinstance(query, str) or not query.strip():
        return None, (jsonify({
            "status": "error",
            "message": "A non-empty string 'query' is required."
        }), 400)

    query = query.strip()
    if len(query) > MAX_QUERY_LENGTH:
        return None, (jsonify({
            "status": "error",
            "message": f"Query must not exceed {MAX_QUERY_LENGTH} characters."
        }), 400)

    language = payload.get("language", "all")
    if not isinstance(language, str):
        return None, (jsonify({
            "status": "error",
            "message": "language must be one of: all, ar, en, ms."
        }), 400)

    language = language.strip().lower()
    if language not in SUPPORTED_LANGUAGES:
        return None, (jsonify({
            "status": "error",
            "message": "language must be one of: all, ar, en, ms."
        }), 400)

    top_k = payload.get("top_k", 3)
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= MAX_TOP_K:
        return None, (jsonify({
            "status": "error",
            "message": f"top_k must be an integer between 1 and {MAX_TOP_K}."
        }), 400)

    return {
        "query": query,
        "language": None if language == "all" else language,
        "language_requested": language,
        "top_k": top_k,
    }, None


def _serialize_result(result, retriever):
    verse_id = result.get("verse_id")
    language = result.get("language") or ""
    arabic_text = result.get("snippet") if language == "ar" else None

    if verse_id and language != "ar":
        arabic_text = retriever.get_arabic_text(verse_id)

    return {
        "record_id": result.get("record_id"),
        "verse_id": verse_id,
        "surah_no": result.get("surah_no"),
        "ayah_no": result.get("ayah_no"),
        "language": language,
        "text": result.get("snippet"),
        "arabic_text": arabic_text,
        "similarity": round(float(result.get("score", 0.0)), 6),
        "source": {
            "source_id": result.get("source_id"),
            "title": result.get("source_title"),
            "publisher": result.get("source_publisher"),
            "url": result.get("source_url"),
            "attribution": result.get("source_attribution"),
        },
        "translator": result.get("translator"),
        "quranenc_record_id": result.get("quranenc_record_id"),
        "footnotes": result.get("footnotes"),
        "verification": {
            "verified": bool(result.get("verified", False)),
            "content_review_status": result.get(
                "content_review_status", "pending"
            ),
        },
        "scope": result.get("scope", "Juz 30"),
    }


def _perform_quran_search():
    payload = request.get_json(silent=True)
    validated, error_response = _validate_search_payload(payload)
    if error_response is not None:
        return error_response

    try:
        retriever = get_quran_retriever()
        results = retriever.search(
            validated["query"],
            top_k=validated["top_k"],
            language=validated["language"],
        )
        serialized = [
            _serialize_result(result, retriever)
            for result in results
        ]

        response = {
            "status": "success",
            "query": validated["query"],
            "language": validated["language_requested"],
            "collection": retriever.collection_name,
            "count": len(serialized),
            "results": serialized,
        }
        return jsonify(response), 200

    except ValueError as exc:
        return jsonify({
            "status": "error",
            "message": str(exc),
        }), 400
    except Exception:
        app.logger.exception("Quran retrieval failed")
        return jsonify({
            "status": "unavailable",
            "message": "Quran retrieval is temporarily unavailable.",
        }), 503


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "project": "QuranBuddies",
        "message": "Welcome to QuranBuddies Backend!",
        "status": "running"
    }), 200


@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({
        "status": "healthy",
        "service": "QuranBuddies Backend API",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }), 200


@app.route("/api/db-health", methods=["GET"])
def database_health():
    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                DATABASE() AS database_name,
                VERSION() AS mysql_version,
                1 AS test_value
        """)

        result = cursor.fetchone()

        return jsonify({
            "status": "connected",
            "database": result["database_name"],
            "mysql_version": result["mysql_version"],
            "test_value": result["test_value"]
        }), 200

    except Exception:
        app.logger.exception("Database connection failed")

        return jsonify({
            "status": "unavailable",
            "message": "Database connection failed."
        }), 503

    finally:
        if cursor is not None:
            cursor.close()

        if connection is not None and connection.is_connected():
            connection.close()


@app.route("/api/quran/health", methods=["GET"])
def quran_health():
    """Check collection counts without loading the embedding model."""
    try:
        from ai_engine.chroma_store import (
            ChromaStore,
            STAGING_COLLECTION,
            VERIFIED_COLLECTION,
        )
        store = ChromaStore()
        staging_count = store.count(STAGING_COLLECTION)
        verified_count = store.count(VERIFIED_COLLECTION)
        return jsonify({
            "status": "connected",
            "service": "QuranBuddies ChromaDB",
            "collections": {
                "staging": {
                    "name": STAGING_COLLECTION,
                    "count": staging_count,
                },
                "verified": {
                    "name": VERIFIED_COLLECTION,
                    "count": verified_count,
                },
            },
        }), 200
    except Exception:
        app.logger.exception("ChromaDB health check failed")
        return jsonify({
            "status": "unavailable",
            "message": "ChromaDB is unavailable.",
        }), 503


@app.route("/api/quran/search", methods=["POST"])
def quran_search():
    """Production-safe search: verified collection only."""
    return _perform_quran_search()



FRONTEND_ROOT = PROJECT_ROOT / "frontend"

FRONTEND_ASSETS = {
    "css": {
        "style.css",
        "tajwid.css",
        "stories.css",
        "feelings.css",
        "translation.css",
        "search.css",
    },
    "js": {
        "api.js",
        "app.js",
        "reader.js",
        "tajweed.js",
        "stories.js",
        "feelings.js",
        "translation.js",
    },
}


@app.get("/app/")
@app.get("/app/index.html")
def frontend_home():

    return send_from_directory(
        FRONTEND_ROOT,
        "index.html",
        max_age=0,
    )


@app.get("/app/<directory>/<filename>")
def frontend_asset(directory, filename):

    if filename not in FRONTEND_ASSETS.get(
        directory, set()
    ):
        abort(404)

    return send_from_directory(
        FRONTEND_ROOT / directory,
        filename,
        max_age=0,
    )


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
