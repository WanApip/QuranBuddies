"""Factory for the production QuranBuddies RAG pipeline."""
from __future__ import annotations

from .chroma_knowledge_retriever import ChromaKnowledgeRetriever
from .mysql_verse_service import MySQLVerseService
from .production_rag import ProductionRAG


def create_production_pipeline(
    *,
    retriever=None,
    verse_service=None,
    llm=None,
    router=None,
    connection_factory=None,
    top_k=3,
):
    """Build production services; dependencies can be injected for tests."""
    if retriever is None:
        retriever = ChromaKnowledgeRetriever()

    if verse_service is None:
        verse_service = MySQLVerseService(
            connection_factory=connection_factory
        )

    if router is None:
        from .query_router import QueryRouter
        router = QueryRouter(production=True)

    if llm is None:
        # Import the OpenAI-compatible SDK client only when the chatbot is
        # actually initialised. This keeps database and adapter tests offline.
        from .llm_client import LLMClient
        llm = LLMClient()

    return ProductionRAG(
        retriever=retriever,
        verse_service=verse_service,
        llm=llm,
        router=router,
        top_k=top_k,
    )
