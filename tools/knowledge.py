from typing import List, Dict, Any


class KnowledgeRetrievalTool:
    """Knowledge retrieval tool.

    Builds a small FAISS index using OpenAI embeddings.
    The prototype intentionally uses the ChatGPT/OpenAI path only.
    """

    def __init__(self, persist_path: str = None, embeddings=None, index_factory=None):
        self.persist_path = persist_path
        self.embeddings = embeddings
        self.index_factory = index_factory
        self._build_index()

    def _build_index(self):
        if self.embeddings is not None and self.index_factory is not None:
            class Document:
                def __init__(self, page_content, metadata):
                    self.page_content = page_content
                    self.metadata = metadata
        else:
            try:
                from langchain_openai import OpenAIEmbeddings
                from langchain_community.vectorstores import FAISS
                from langchain_core.documents import Document
            except Exception as exc:
                raise RuntimeError(
                    "OpenAI-backed knowledge retrieval requires langchain-openai, "
                    "langchain-community, and langchain-core. Install requirements.txt."
                ) from exc

        docs = [
            Document(page_content="Do not bounce interfaces on core routers during trading hours.", metadata={"id": "policy-1", "tags": ["trading-hours", "core"]}),
            Document(page_content="Maintenance windows must be approved and require at least two hours notice.", metadata={"id": "policy-2", "tags": ["maintenance", "change-mgmt"]}),
            Document(page_content="Edge routers can be drained outside peak hours; draining requires BGP graceful restart support.", metadata={"id": "policy-3", "tags": ["edge", "drain"]}),
        ]
        embeddings = self.embeddings if self.embeddings is not None else OpenAIEmbeddings()
        index_factory = self.index_factory if self.index_factory is not None else FAISS.from_documents
        self.index = index_factory(docs, embeddings)

    def query(self, query_text: str, top_k: int = 3) -> List[Dict[str, Any]]:
        results = self.index.similarity_search_with_relevance_scores(query_text, k=top_k)
        out = []
        for doc, score in results:
            out.append({"text": doc.page_content, "metadata": doc.metadata, "score": float(score)})
        return out
