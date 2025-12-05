"""
rag_memory.py
Chroma-based memory store for RAG.
Stores: id, document text (code or conversation), metadata, and embeddings (via GeminiClient).
"""
import os
import chromadb
from typing import List, Dict, Any
from llm_client import GeminiClient

CHROMA_DIR = "./chroma_db"

class RAGMemory:
    def __init__(self):
        # In-process default Chroma client
        # For persistent storage or a servered Chroma, adapt client creation
        self.client = chromadb.Client()
        self.collection_name = "agent_memory"
        try:
            self.collection = self.client.get_collection(self.collection_name)
        except Exception:
            self.collection = self.client.create_collection(name=self.collection_name)
        self._embedder = GeminiClient()

    def add_entry(self, key: str, text: str, metadata: Dict[str, Any] = None):
        metadata = metadata or {}
        embedding = self._embedder.embed_texts([text])[0]
        self.collection.upsert(ids=[key], documents=[text], metadatas=[metadata], embeddings=[embedding])

    def search(self, query: str, n_results: int = 3) -> List[str]:
        query_embedding = self._embedder.embed_texts([query])[0]
        results = self.collection.query(query_embeddings=[query_embedding], n_results=n_results)
        docs = []
        if results and isinstance(results, dict) and "documents" in results:
            docs = results["documents"][0] if results["documents"] else []
        elif hasattr(results, "documents"):
            docs = results.documents[0] if results.documents else []
        return docs

    def all_items(self):
        return self.collection.get()
