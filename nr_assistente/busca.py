"""Embeddings e busca de trechos das NRs."""

from __future__ import annotations

import re

from nr_assistente import config
from nr_assistente.vectorstore import Qdrant

ITEM_CITADO = re.compile(r"\b([4-6](?:\.\d{1,2}){1,4})\b")
NR_CITADA = re.compile(r"\bNR[\s-]*0?([4-6])\b", re.I)


def embed(textos: list[str], lote: int = 25) -> list[list[float]]:
    """Gera embeddings respeitando a cota por minuto.

    Na cota gratuita do Gemini cada texto de um lote conta como uma requisição
    (limite de 100/min), então o ritmo é controlado por textos/minuto (EMBED_RPM).
    """
    import os
    import time

    from openai import RateLimitError

    cfg = config.carregar()
    cliente = config.cliente_openai()
    por_minuto = float(os.getenv("EMBED_RPM", "80"))
    vetores: list[list[float]] = []
    for i in range(0, len(textos), lote):
        parte = textos[i:i + lote]
        for tentativa in range(5):
            try:
                # "float" evita o caminho base64 do SDK, que importa numpy (DLL bloqueada
                # pela política de aplicativos do Windows no processo do servidor MCP).
                resp = cliente.embeddings.create(
                    model=cfg.embedding_model, input=parte, encoding_format="float"
                )
                break
            except RateLimitError:
                if tentativa == 4:
                    raise
                time.sleep(30 * (tentativa + 1))
        vetores += [d.embedding for d in resp.data]
        if i + lote < len(textos):
            time.sleep(60 * len(parte) / por_minuto)
    return vetores


def _loja() -> Qdrant:
    cfg = config.carregar()
    return Qdrant(cfg.qdrant_url, cfg.colecao)


def buscar(pergunta: str, k: int = 5, nr: str | None = None) -> list[dict]:
    """Busca semântica + atalho exato: se a pergunta cita um item (ex.: 'item 5.4.13'),
    esse item entra primeiro, mesmo que a similaridade não o traga."""
    loja = _loja()
    nr = nr or (f"NR-0{m.group(1)}" if (m := NR_CITADA.search(pergunta)) else None)
    exatos: list[dict] = []
    for item in ITEM_CITADO.findall(pergunta):
        exatos += loja.por_item(item, nr=nr)
    semanticos = loja.buscar(embed([pergunta])[0], limite=k, nr=nr)
    vistos, saida = set(), []
    for t in exatos + semanticos:
        if t["id"] not in vistos:
            vistos.add(t["id"])
            saida.append(t)
    return saida[:k + len(exatos)]
