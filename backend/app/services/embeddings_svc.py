from langchain_openai import OpenAIEmbeddings


def dims_for_embedding_model(model: str) -> int:
    ml = model.lower()
    if "large" in ml and "embedding-3" in ml:
        return 3072
    return 1536


def build_embeddings(
    openai_api_key: str,
    model: str,
    *,
    base_url: str | None = None,
    dimensions_override: int | None = None,
) -> OpenAIEmbeddings:
    kw: dict[str, object] = {"model": model, "openai_api_key": openai_api_key or "missing-key"}
    if base_url:
        kw["base_url"] = base_url.strip()
        # Ollama's OpenAI-compatible embeddings endpoint expects text strings, not token-id arrays.
        # LangChain's default length-safe mode may tokenize first, which Ollama rejects.
        kw["check_embedding_ctx_length"] = False
    else:
        ml = model.lower()
        if dimensions_override is not None and dimensions_override > 0:
            kw["dimensions"] = dimensions_override
        elif "embedding-3" in ml:
            kw["dimensions"] = dims_for_embedding_model(model)

    return OpenAIEmbeddings(**kw)
