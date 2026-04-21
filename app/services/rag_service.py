"""
app/services/rag_service.py
-----------------------------
ChromaDB-based Retrieval Augmented Generation (RAG) for real-time admissions Q&A.

When a student asks a specific question mid-call (e.g. "What GRE do I need for
Georgia Tech MS CS?"), the agent queries this knowledge base and injects
the retrieved facts into the LLM prompt — so Aria answers with real data,
not hallucinations.

Architecture:
  - ChromaDB runs locally (no cloud, no Pinecone)
  - Embedding model: all-MiniLM-L6-v2 via sentence-transformers
  - Collection: admissions_kb (populated by data/seed_kb.py)
  - Query: top-2 most similar documents per utterance

Usage:
    rag = RAGService()
    rag.initialize()          # call once at startup
    docs = rag.query("GRE for MIT EECS?", n_results=2)
"""

import os
from typing import List, Optional
from pathlib import Path

# ChromaDB and sentence-transformers are optional at import time —
# if not installed, RAGService will gracefully degrade.
try:
    import chromadb
    from chromadb.config import Settings as ChromaSettings
    CHROMA_AVAILABLE = True
except ImportError:
    CHROMA_AVAILABLE = False
    print("[RAG] chromadb not installed — RAG disabled. Run: pip install chromadb sentence-transformers")

try:
    from sentence_transformers import SentenceTransformer
    ST_AVAILABLE = True
except ImportError:
    ST_AVAILABLE = False


# Path where ChromaDB stores its local database on disk
CHROMA_DB_PATH = str(Path(__file__).resolve().parents[2] / "chroma_db")
COLLECTION_NAME = "admissions_kb"
EMBEDDING_MODEL = "all-MiniLM-L6-v2"


class RAGService:
    """
    Local ChromaDB-backed knowledge base for admissions facts.
    Thread-safe for concurrent reads (query is read-only after seeding).
    """

    def __init__(self):
        self._client     = None
        self._collection = None
        self._embedder   = None
        self._ready      = False

    def initialize(self) -> bool:
        """
        Loads ChromaDB and the embedding model.
        Call this once at app startup (in AppResources init or lifespan).
        Returns True if successfully initialised.
        """
        if not CHROMA_AVAILABLE or not ST_AVAILABLE:
            print("[RAG] Dependencies missing — RAG service disabled.")
            return False

        try:
            # Load sentence-transformers embedding model (cached after first download)
            print(f"[RAG] Loading embedding model: {EMBEDDING_MODEL} ...")
            self._embedder = SentenceTransformer(EMBEDDING_MODEL)

            # Create/reconnect to local ChromaDB
            self._client = chromadb.PersistentClient(
                path=CHROMA_DB_PATH,
                settings=ChromaSettings(anonymized_telemetry=False),
            )

            # Get or create the collection (no-op if already exists from seed_kb.py)
            self._collection = self._client.get_or_create_collection(
                name=COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )

            count = self._collection.count()
            print(f"[RAG] Collection '{COLLECTION_NAME}' ready -- {count} documents.")

            if count == 0:
                print("[RAG] WARNING: Collection is empty! Run: python data/seed_kb.py")

            self._ready = True
            return True

        except Exception as e:
            print(f"[RAG] Initialization error: {e}")
            return False

    def query(self, text: str, n_results: int = 2) -> List[str]:
        """
        Semantic search over the admissions knowledge base.

        Args:
            text:      The student's question / utterance
            n_results: Number of top documents to retrieve

        Returns:
            List of document strings (facts) to inject into LLM context.
            Empty list if RAG is not ready or no results found.
        """
        if not self._ready or not self._collection:
            return []

        try:
            # Embed the query using the same model used during seeding
            query_embedding = self._embedder.encode(text).tolist()

            results = self._collection.query(
                query_embeddings=[query_embedding],
                n_results=min(n_results, self._collection.count()),
                include=["documents"],
            )

            docs: List[str] = results.get("documents", [[]])[0]
            return [d for d in docs if d]

        except Exception as e:
            print(f"[RAG] Query error: {e}")
            return []

    def add_documents(self, texts: List[str], ids: List[str]) -> bool:
        """
        Add documents to the ChromaDB collection.
        Used by data/seed_kb.py to populate the knowledge base.
        """
        if not self._ready or not self._collection or not self._embedder:
            return False

        try:
            embeddings = [self._embedder.encode(t).tolist() for t in texts]
            self._collection.add(
                documents=texts,
                embeddings=embeddings,
                ids=ids,
            )
            return True
        except Exception as e:
            print(f"[RAG] Add documents error: {e}")
            return False

    @property
    def is_ready(self) -> bool:
        return self._ready
