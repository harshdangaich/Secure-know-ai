from openai import AsyncOpenAI

from app.config import Settings


SYSTEM_TRANSLATE_TEMPLATE = """You translate user text faithfully and concisely into {lang_name}.
Preserve markdown structure and citations like [document_id:X chunk:Y].
Output only the translation, no preamble."""


LANGUAGE_NAMES = {
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "hi": "Hindi",
    "zh": "Simplified Chinese",
    "ja": "Japanese",
    "pt": "Portuguese",
}


class TranslationService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

        self.client = None

        key = settings.inference_api_key()
        if settings.dev_mock_llm:
            pass
        elif key.strip():
            kw: dict[str, object] = {"api_key": key}
            bu = settings.openai_compatible_base_url.strip()
            if bu:
                kw["base_url"] = bu
            self.client = AsyncOpenAI(**kw)

    def _normalize_locale(self, code: str) -> str:
        if not code:
            return ""
        primary = code.split("-")[0].lower()
        return primary

    async def translate(self, text: str, *, target_locale: str) -> str:
        if self.client is None or not target_locale.strip():
            return text
        tgt = self._normalize_locale(target_locale)
        if tgt == "" or tgt == self._normalize_locale(self.settings.default_locale):
            return text
        name = LANGUAGE_NAMES.get(tgt, tgt.upper())
        system = SYSTEM_TRANSLATE_TEMPLATE.format(lang_name=name)
        resp = await self.client.chat.completions.create(
            model=self.settings.openai_chat_model,
            temperature=0.2,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": text},
            ],
        )
        out = resp.choices[0].message.content if resp.choices else None
        return (out or text).strip()

    async def to_english_query(self, text: str, *, source_locale: str) -> str:
        """Normalize queries for multilingual retrieval."""

        if self.client is None:
            return text

        src = self._normalize_locale(source_locale)
        if not src or src == self._normalize_locale(self.settings.default_locale):
            return text

        tgt = LANGUAGE_NAMES["en"]
        system = f"Translate the following user query into fluent {tgt}. Output only the query."
        resp = await self.client.chat.completions.create(
            model=self.settings.openai_chat_model,
            temperature=0.15,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": text},
            ],
        )
        q = resp.choices[0].message.content.strip() if resp.choices else text
        return q or text
