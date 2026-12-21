"""Flask chat endpoint for the QuranBuddies production RAG pipeline.

The route is deliberately dependency-injectable for offline tests. It keeps
only a bounded Context object per conversation ID; it does not persist raw
messages or generated answers.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from uuid import uuid4

from flask import Blueprint, current_app, jsonify, request

from ai_engine.conversation_context import Context


MAX_MESSAGE_LENGTH = 2000
MAX_CONVERSATION_ID_LENGTH = 100
SESSION_TTL_SECONDS = 30 * 60
MAX_SESSIONS = 1000
_CONVERSATION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,99}$")


class LazyLLMClient:
    """Initialise DeepSeek only if RAG actually needs generation.

    With the current unverified/empty knowledge collections, ProductionRAG
    should abstain locally and never need an API key or network call.
    """

    def __init__(self):
        self._client = None
        self._lock = threading.Lock()

    def generate(self, messages, json_mode=False):
        if self._client is None:
            with self._lock:
                if self._client is None:
                    from ai_engine.llm_client import LLMClient
                    self._client = LLMClient()
        return self._client.generate(messages, json_mode=json_mode)


@dataclass
class _Conversation:
    context: Context = field(default_factory=Context)
    lock: threading.RLock = field(default_factory=threading.RLock)
    last_access: float = field(default_factory=time.monotonic)


class ConversationStore:
    """Bounded in-memory context store; only compact context fields are kept."""

    def __init__(
        self,
        ttl_seconds: int = SESSION_TTL_SECONDS,
        max_sessions: int = MAX_SESSIONS,
    ):
        if ttl_seconds <= 0 or max_sessions <= 0:
            raise ValueError("Session limits must be positive.")
        self.ttl_seconds = ttl_seconds
        self.max_sessions = max_sessions
        self._items: OrderedDict[str, _Conversation] = OrderedDict()
        self._lock = threading.RLock()

    def get_or_create(self, conversation_id: str) -> _Conversation:
        now = time.monotonic()
        with self._lock:
            expired = [
                key for key, item in self._items.items()
                if now - item.last_access > self.ttl_seconds
            ]
            for key in expired:
                self._items.pop(key, None)

            item = self._items.get(conversation_id)
            if item is None:
                while len(self._items) >= self.max_sessions:
                    self._items.popitem(last=False)
                item = _Conversation()
                self._items[conversation_id] = item
            else:
                self._items.move_to_end(conversation_id)

            item.last_access = now
            return item

    def __len__(self):
        with self._lock:
            return len(self._items)


_DEFAULT_SESSION_STORE = ConversationStore()
_pipeline = None
_pipeline_lock = threading.Lock()


def _default_pipeline_provider():
    """Create the production pipeline once per Flask worker."""
    global _pipeline
    if _pipeline is None:
        with _pipeline_lock:
            if _pipeline is None:
                from ai_engine.production_rag_factory import create_production_pipeline
                _pipeline = create_production_pipeline(llm=LazyLLMClient())
    return _pipeline


def create_chat_blueprint(
    *,
    pipeline_provider=None,
    session_store=None,
):
    """Create the /api/chat blueprint.

    Args:
        pipeline_provider: Callable returning an object with chat(message, context).
            Defaults to the real MySQL + verified-Chroma production pipeline.
        session_store: Optional ConversationStore, primarily for testing.
    """
    provider = pipeline_provider or _default_pipeline_provider
    store = (session_store if session_store is not None else _DEFAULT_SESSION_STORE)
    blueprint = Blueprint("quranbuddies_chat_api", __name__)

    @blueprint.post("/api/chat")
    def chat():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({
                "status": "error",
                "message": "Request body must be a JSON object.",
            }), 400

        message = payload.get("message")
        if not isinstance(message, str) or not message.strip():
            return jsonify({
                "status": "error",
                "message": "A non-empty string 'message' is required.",
            }), 400

        message = message.strip()
        if len(message) > MAX_MESSAGE_LENGTH:
            return jsonify({
                "status": "error",
                "message": f"message must not exceed {MAX_MESSAGE_LENGTH} characters.",
            }), 400

        conversation_id = payload.get("conversation_id")
        if conversation_id is None:
            conversation_id = f"qb-{uuid4().hex}"
        elif (
            not isinstance(conversation_id, str)
            or not conversation_id
            or len(conversation_id) > MAX_CONVERSATION_ID_LENGTH
            or not _CONVERSATION_ID_RE.fullmatch(conversation_id)
        ):
            return jsonify({
                "status": "error",
                "message": "conversation_id must be 1–100 safe characters.",
            }), 400

        if conversation_id.startswith("qb-dev-"):
            return jsonify({
                "status": "error",
                "message": "Development conversation IDs are not accepted."
            }), 400

        session = store.get_or_create(conversation_id)

        try:
            # Serialise requests belonging to the same conversation so that
            # follow-up context cannot be concurrently mutated.
            with session.lock:
                result = provider().chat(message, session.context)

            if not isinstance(result, dict):
                raise TypeError("RAG pipeline returned an invalid response.")

            answer = result.get("answer")
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("RAG pipeline returned an empty answer.")

            response = {
                "status": "success",
                "conversation_id": conversation_id,
                "detected_language": result.get("detected_language"),
                "intent": result.get("intent"),
                "answer": answer,
                "citations": result.get("citations") or [],
                "citation_details": result.get("citation_details") or [],
                "verses": result.get("verses") or [],
                "tajweed_annotations": result.get("tajweed_annotations") or [],
                "confidence_status": result.get(
                    "confidence_status", "insufficient_evidence"
                ),
                "processing_ms": result.get("processing_ms", 0),
            }
            # Optional diagnostic route is safe to expose; internal exceptions,
            # prompts, credentials and provider error text are never returned.
            if isinstance(result.get("route"), str):
                response["route"] = result["route"]

            return jsonify(response), 200

        except Exception:
            current_app.logger.exception("QuranBuddies chat request failed")
            return jsonify({
                "status": "unavailable",
                "conversation_id": conversation_id,
                "message": (
                    "Chat service is temporarily unavailable. "
                    "Please try again later."
                ),
            }), 503

    return blueprint


def register_chat_routes(app, *, pipeline_provider=None, session_store=None):
    """Register the chat blueprint on an existing Flask app."""
    app.register_blueprint(
        create_chat_blueprint(
            pipeline_provider=pipeline_provider,
            session_store=session_store,
        )
    )
