from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from pathlib import Path
from threading import Lock
from urllib.parse import urlparse

from langchain_community.vectorstores.faiss import FAISS
from langchain_core.documents import Document

import weaviate
import weaviate.classes as wvc
from weaviate.classes.config import Configure, DataType, Property
from weaviate.classes.init import AdditionalConfig, Timeout
from weaviate.classes.query import Filter, MetadataQuery

from app.config import Settings
from app.services.embeddings_svc import build_embeddings


class VectorBackend(ABC):
    embeddings: object

    def __init__(self, settings: Settings, embeddings_model_override: str = "") -> None:
        self.settings = settings
        model = embeddings_model_override or settings.openai_embedding_model
        self.embedding_model_key = model
        api_key = settings.inference_api_key()
        base = settings.openai_compatible_base_url.strip() or None
        dims_ov = settings.embedding_dimensions_override if settings.embedding_dimensions_override > 0 else None
        if not api_key.strip():
            raise RuntimeError(
                "No embedding provider configured. Set OPENAI_API_KEY, "
                "OPENAI_COMPATIBLE_BASE_URL, or DEV_MOCK_LLM=true."
            )
        self.embeddings = build_embeddings(
            api_key,
            model,
            base_url=base,
            dimensions_override=dims_ov,
        )

    @abstractmethod
    async def add_chunks(self, document_id: int, chunks: list[str]) -> int: ...

    @abstractmethod
    async def delete_document_chunks(self, document_id: int) -> None: ...

    @abstractmethod
    async def similarity(self, query: str, top_k: int) -> list[Document]: ...


class FaissBackend(VectorBackend):
    lock = Lock()

    def __init__(self, settings: Settings, embeddings_model_override: str = "") -> None:
        super().__init__(settings, embeddings_model_override)
        root = Path("data/faiss_index")
        root.mkdir(parents=True, exist_ok=True)
        self.persist_dir = root

    def _get_store_sync(self) -> FAISS:
        fp = self.persist_dir / "index.faiss"
        emb = self.embeddings
        if fp.exists():
            return FAISS.load_local(
                str(self.persist_dir),
                emb,
                index_name="index",
                allow_dangerous_deserialization=True,
            )
        bootstrap = "__bootstrap_secure_know_ai__"
        store = FAISS.from_texts([bootstrap], emb, metadatas=[{"document_id": "-1"}])
        store.save_local(str(self.persist_dir), index_name="index")
        return FAISS.load_local(
            str(self.persist_dir),
            emb,
            index_name="index",
            allow_dangerous_deserialization=True,
        )

    def _purge_bootstrap_docs(self, store: FAISS) -> FAISS:
        kv = getattr(store.docstore, "_dict", {})
        survivor: list[Document] = []
        for _nid, doc in kv.items():
            md = getattr(doc, "metadata", {}) or {}
            if str(md.get("document_id")) == "-1":
                continue
            survivor.append(doc)
        if not survivor:
            return store
        texts = [d.page_content for d in survivor]
        meta = [(d.metadata or {}) for d in survivor]
        fresh = FAISS.from_texts(texts, self.embeddings, metadatas=meta)
        fresh.save_local(str(self.persist_dir), index_name="index")
        return fresh

    async def add_chunks(self, document_id: int, chunks: list[str]) -> int:
        if not chunks:
            return 0

        def inner() -> int:
            with FaissBackend.lock:
                store = self._get_store_sync()
                store = self._purge_bootstrap_docs(store)
                metas = [{"document_id": str(document_id), "chunk_index": i} for i in range(len(chunks))]
                store.add_texts(chunks, metadatas=metas)
                store.save_local(str(self.persist_dir), index_name="index")
                return len(chunks)

        return await asyncio.to_thread(inner)

    async def delete_document_chunks(self, document_id: int) -> None:
        def inner() -> None:
            with FaissBackend.lock:
                store = self._get_store_sync()
                kv = getattr(store.docstore, "_dict", {})
                survivor: list[Document] = []
                for _nid, doc in kv.items():
                    md = getattr(doc, "metadata", {}) or {}
                    if str(md.get("document_id", "")) == str(document_id):
                        continue
                    survivor.append(doc)
                if not survivor:
                    boot = "__bootstrap_secure_know_ai__"
                    empty = FAISS.from_texts(
                        [boot], self.embeddings, metadatas=[{"document_id": "-1"}]
                    )
                    empty.save_local(str(self.persist_dir), index_name="index")
                    return
                texts = [d.page_content for d in survivor]
                meta = [d.metadata or {} for d in survivor]
                rebuilt = FAISS.from_texts(texts, self.embeddings, metadatas=meta)
                rebuilt.save_local(str(self.persist_dir), index_name="index")

        await asyncio.to_thread(inner)

    async def similarity(self, query: str, top_k: int) -> list[Document]:
        def inner() -> list[Document]:
            with FaissBackend.lock:
                store = self._get_store_sync()
                hits = store.similarity_search(query, k=top_k)
                return [
                    Document(page_content=h.page_content, metadata=h.metadata or {})
                    for h in hits
                    if str((h.metadata or {}).get("document_id", "")) != "-1"
                ]

        return await asyncio.to_thread(inner)


class WeaviateBackend(VectorBackend):
    def __init__(self, settings: Settings, embeddings_model_override: str = "") -> None:
        super().__init__(settings, embeddings_model_override)
        self.collection_name = settings.weaviate_collection

    def _host_ports(self) -> tuple[str, int, int]:
        parsed = urlparse(self.settings.weaviate_url)
        host = parsed.hostname or "localhost"
        http_port = parsed.port or (443 if parsed.scheme == "https" else 8080)
        grpc_port = int(self.settings.weaviate_grpc_port or 50051)
        return host, http_port, grpc_port

    def _client(self) -> weaviate.WeaviateClient:
        host, http_port, grpc_port = self._host_ports()
        secure = urlparse(self.settings.weaviate_url).scheme == "https"
        auth_credentials = (
            wvc.init.Auth.api_key(self.settings.weaviate_api_key)
            if (self.settings.weaviate_api_key or "").strip()
            else None
        )
        return weaviate.connect_to_custom(
            http_host=host,
            http_port=http_port,
            http_secure=secure,
            grpc_host=host,
            grpc_port=grpc_port,
            grpc_secure=secure,
            auth_credentials=auth_credentials,
            skip_init_checks=True,
            additional_config=AdditionalConfig(timeout=Timeout(init=60, query=120, insert=120)),
        )

    def ensure_schema_sync(self, client: weaviate.WeaviateClient) -> None:
        if client.collections.exists(self.collection_name):
            return
        client.collections.create(
            name=self.collection_name,
            vectorizer_config=Configure.Vectorizer.none(),
            properties=[
                Property(name="text", data_type=DataType.TEXT),
                Property(name="document_id", data_type=DataType.INT),
                Property(name="chunk_index", data_type=DataType.INT),
            ],
        )

    async def add_chunks(self, document_id: int, chunks: list[str]) -> int:
        if not chunks:
            return 0

        def inner_write() -> int:
            vectors = self.embeddings.embed_documents(chunks)
            client = self._client()
            try:
                client.connect()
                self.ensure_schema_sync(client)
                col = client.collections.get(self.collection_name)
                for i, txt in enumerate(chunks):
                    col.data.insert(
                        properties={
                            "text": txt[:32000],
                            "document_id": document_id,
                            "chunk_index": i,
                        },
                        vector=vectors[i],
                    )
            finally:
                client.close()
            return len(chunks)

        return await asyncio.to_thread(inner_write)

    async def delete_document_chunks(self, document_id: int) -> None:
        def inner() -> None:
            client = self._client()
            try:
                client.connect()
                if not client.collections.exists(self.collection_name):
                    return
                col = client.collections.get(self.collection_name)
                col.data.delete_many(where=Filter.by_property("document_id").equal(document_id))
            except Exception:
                pass
            finally:
                try:
                    client.close()
                except Exception:
                    pass

        await asyncio.to_thread(inner)

    async def similarity(self, query: str, top_k: int) -> list[Document]:
        vec = await asyncio.to_thread(self.embeddings.embed_query, query)

        def inner(v: list[float]) -> list[Document]:
            docs: list[Document] = []
            client = self._client()
            try:
                client.connect()
                if not client.collections.exists(self.collection_name):
                    return []
                col = client.collections.get(self.collection_name)
                res = col.query.near_vector(
                    near_vector=v,
                    limit=top_k,
                    return_metadata=MetadataQuery(distance=True),
                    return_properties=["text", "document_id", "chunk_index"],
                )
                for hit in getattr(res, "objects", []) or []:
                    props = hit.properties or {}
                    txt = props.get("text")
                    if txt is None:
                        continue
                    docs.append(
                        Document(
                            page_content=str(txt),
                            metadata={
                                "document_id": str(props.get("document_id")),
                                "chunk_index": props.get("chunk_index"),
                            },
                        )
                    )
                return docs
            except Exception:
                return docs
            finally:
                try:
                    client.close()
                except Exception:
                    pass

        return await asyncio.to_thread(inner, vec)


def create_vector_backend(settings: Settings, embedding_override: str = "") -> VectorBackend:
    if settings.vector_backend.lower() == "faiss":
        return FaissBackend(settings, embedding_override)
    return WeaviateBackend(settings, embedding_override)
