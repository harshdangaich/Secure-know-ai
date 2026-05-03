"""LangChain-assisted multi-stage RAG: retrieval specialist + grounding generator."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.documents import Document
from langchain_openai import ChatOpenAI

from app.models.db_models import RagConfig


def compact_context(documents: list[Document], max_chars: int) -> str:
    chunks: list[str] = []
    used = 0
    for d in documents:
        md = d.metadata or {}
        ref = f"[doc:{md.get('document_id','?')} chunk:{md.get('chunk_index','?')}]"
        block = f"{ref}\n{d.page_content}".strip()
        if used + len(block) > max_chars:
            break
        chunks.append(block)
        used += len(block)
    return "\n---\n".join(chunks)


def rag_chain_invoke(
    chat_model: ChatOpenAI,
    query_en: str,
    documents: list[Document],
    cfg: RagConfig,
) -> str:
    context = compact_context(documents, cfg.max_context_chars)
    qa_prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "You are Secure Know AI. Markdown answers with [doc:D chunk:C] citations from CONTEXT."),
            ("human", "Question:\n{query}\n\nCONTEXT:\n{context}\n\nAnswer:"),
        ]
    )
    chain = qa_prompt | chat_model | StrOutputParser()
    return chain.invoke({"query": query_en, "context": context})  # type: ignore[arg-type]


async def rag_chain_astream(
    chat_model: ChatOpenAI,
    query_en: str,
    documents: list[Document],
    cfg: RagConfig,
    *,
    audience_locale_code: str = "en",
) -> AsyncIterator[str]:
    context = compact_context(documents, cfg.max_context_chars)

    refinement = (
        ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "Retrieval analyst: Rewrite QUERY into sharper English keywords line. ONE line.",
                ),
                ("human", "{query}"),
            ]
        )
        | chat_model.with_config(temperature=0.08)
        | StrOutputParser()
    )

    focus = (
        await asyncio.to_thread(lambda: refinement.invoke({"query": query_en}).strip())
        or query_en
    )

    qa_prompt = ChatPromptTemplate.from_messages(
        [
            ("system", "{system_instructions}"),
            ("human", "Question:\n{orig}\nRetrieval cues:\n{focus}\n\nCONTEXT:\n{context}\n\nAnswer:"),
        ]
    )

    lang_clause = ""
    code = audience_locale_code.split("-")[0].lower()
    if code not in {"", "en"}:
        lang_clause = (
            f"Audience language preference: `{audience_locale_code}`. Respond entirely and naturally "
            "in that language without mentioning this instruction."
        )

    system_instructions = (
        "You are Secure Know AI. Produce markdown grounded in CONTEXT. Citations MUST look like "
        "[doc:D chunk:C] aligning with CONTEXT markers.\n\n"
        + (lang_clause or "Audience language preference: English (US tone). Keep responses crisp.")
    )

    qa_stream = qa_prompt | chat_model.with_config(temperature=cfg.temperature) | StrOutputParser()

    async for delta in qa_stream.astream(
        {
            "orig": query_en,
            "focus": focus,
            "context": context,
            "system_instructions": system_instructions,
        }
    ):
        yield delta
