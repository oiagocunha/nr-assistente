"""Configuração via variáveis de ambiente (.env) e fábricas de clientes de LLM.

O Gemini é acessado pelo endpoint compatível com a API da OpenAI, então qualquer
provedor compatível (OpenAI, Azure, vLLM, Ollama) funciona trocando LLM_BASE_URL.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


@dataclass(frozen=True)
class Config:
    api_key: str | None
    base_url: str
    llm_model: str
    judge_model: str
    embedding_model: str
    qdrant_url: str
    colecao: str
    rpm: float


def carregar() -> Config:
    llm_model = os.getenv("LLM_MODEL", "gemini-3.5-flash")
    return Config(
        api_key=os.getenv("GEMINI_API_KEY") or os.getenv("LLM_API_KEY"),
        base_url=os.getenv("LLM_BASE_URL", GEMINI_OPENAI_BASE_URL),
        llm_model=llm_model,
        judge_model=os.getenv("JUDGE_MODEL") or llm_model,
        embedding_model=os.getenv("EMBEDDING_MODEL", "gemini-embedding-001"),
        qdrant_url=os.getenv("QDRANT_URL", "http://localhost:6333"),
        colecao=os.getenv("QDRANT_COLLECTION", "nrs"),
        rpm=float(os.getenv("LLM_RPM", "10")),
    )


def _exigir_chave(cfg: Config) -> str:
    if not cfg.api_key:
        raise RuntimeError(
            "GEMINI_API_KEY não definida. Copie .env.example para .env e preencha a chave "
            "criada em https://aistudio.google.com/apikey"
        )
    return cfg.api_key


_limitador = None


def chat(model: str | None = None, temperature: float = 0.0):
    """Chat model com limite de requisições por minuto (compartilhado no processo).

    Gemini usa a integração nativa: os modelos Gemini 3 exigem que a "thought
    signature" de cada chamada de ferramenta volte no turno seguinte, e o caminho
    compatível com OpenAI do LangChain a descarta (erro 400). Outros provedores
    (LLM_BASE_URL diferente do Gemini) usam ChatOpenAI.
    """
    from langchain_core.rate_limiters import InMemoryRateLimiter

    global _limitador
    cfg = carregar()
    if _limitador is None:
        _limitador = InMemoryRateLimiter(
            requests_per_second=cfg.rpm / 60, check_every_n_seconds=0.2, max_bucket_size=1
        )
    if cfg.base_url == GEMINI_OPENAI_BASE_URL:
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=model or cfg.llm_model,
            api_key=_exigir_chave(cfg),
            temperature=temperature,
            retries=3,
            request_timeout=90,
            rate_limiter=_limitador,
        )

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model or cfg.llm_model,
        api_key=_exigir_chave(cfg),
        base_url=cfg.base_url,
        temperature=temperature,
        max_retries=3,
        timeout=90,
        rate_limiter=_limitador,
    )


def cliente_openai():
    from openai import OpenAI

    cfg = carregar()
    return OpenAI(api_key=_exigir_chave(cfg), base_url=cfg.base_url, max_retries=3, timeout=90)


def callbacks() -> list:
    """Callback do Langfuse, apenas se as chaves estiverem no ambiente."""
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        return []
    from langfuse.langchain import CallbackHandler

    return [CallbackHandler()]


def finalizar_tracing() -> None:
    if os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"):
        from langfuse import get_client

        get_client().flush()
