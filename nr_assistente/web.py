"""Interface web: uma API sobre o agente e uma página de chat.

A página mostra, além da resposta, como ela foi obtida: a rota escolhida, as ferramentas
chamadas (argumentos e resultado) e os trechos da norma usados.

Uso: python -m nr_assistente.web   ->  http://127.0.0.1:8010
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from nr_assistente import config
from nr_assistente.agente import _como_lista, agente

PAGINA = Path(__file__).parent / "static" / "index.html"
LIMITE_PERGUNTA = 1000


def _resultado(conteudo):
    """Resultado de uma ferramenta como JSON, se der; senão, o texto."""
    try:
        lista = _como_lista(conteudo)
    except (ValueError, TypeError, KeyError):
        return conteudo if isinstance(conteudo, str) else str(conteudo)
    return lista[0] if len(lista) == 1 else lista


def detalhar(estado: dict) -> dict:
    """Resposta final + o caminho até ela, no formato que a página exibe."""
    mensagens = estado["messages"]
    resultados = {m.tool_call_id: m for m in mensagens if isinstance(m, ToolMessage)}
    ferramentas = []
    for m in mensagens:
        if not isinstance(m, AIMessage):
            continue
        for chamada in m.tool_calls or []:
            msg = resultados.get(chamada["id"])
            ferramentas.append({
                "nome": chamada["name"],
                "args": chamada["args"],
                "resultado": _resultado(msg.content) if msg else None,
                "erro": bool(msg and msg.status == "error"),
            })
    return {
        "resposta": mensagens[-1].text,
        "rota": estado.get("rota"),
        "ferramentas": ferramentas,
        "trechos": [
            {k: t.get(k) for k in ("citacao", "secao", "texto")} for t in estado.get("trechos", [])
        ],
    }


def _e_cota(e: Exception) -> bool:
    texto = repr(e)
    return "RESOURCE_EXHAUSTED" in texto or "429" in texto


def criar_app(fabrica_agente=agente) -> Starlette:
    """fabrica_agente: context manager assíncrono que entrega o grafo compilado.
    Os testes passam um agente com LLM falso."""

    @asynccontextmanager
    async def ciclo_de_vida(app: Starlette):
        # Uma sessão MCP para o servidor inteiro, como na CLI.
        async with fabrica_agente() as grafo:
            app.state.grafo = grafo
            # Um pedido por vez: a cota gratuita é de poucas requisições por minuto.
            app.state.trava = asyncio.Lock()
            yield
        config.finalizar_tracing()

    async def pagina(_: Request):
        return FileResponse(PAGINA)

    async def perguntar(request: Request):
        try:
            corpo = await request.json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            return JSONResponse({"erro": "Corpo inválido: envie JSON em UTF-8."}, status_code=400)
        pergunta = str(corpo.get("pergunta", "")).strip() if isinstance(corpo, dict) else ""
        if not pergunta:
            return JSONResponse({"erro": "Escreva uma pergunta."}, status_code=400)
        if len(pergunta) > LIMITE_PERGUNTA:
            return JSONResponse(
                {"erro": f"Pergunta longa demais (máximo {LIMITE_PERGUNTA} caracteres)."},
                status_code=400)

        t0 = time.perf_counter()
        async with request.app.state.trava:
            try:
                estado = await request.app.state.grafo.ainvoke(
                    {"messages": [HumanMessage(pergunta)]},
                    config={"callbacks": config.callbacks(), "recursion_limit": 12,
                            "metadata": {"origem": "web"}},
                )
            except Exception as e:  # noqa: BLE001
                if _e_cota(e):
                    return JSONResponse(
                        {"erro": "A cota gratuita da API do Gemini acabou por agora. "
                                 "Tente de novo em alguns minutos."}, status_code=503)
                return JSONResponse({"erro": f"Falha ao responder: {type(e).__name__}"},
                                    status_code=500)
        return JSONResponse({**detalhar(estado), "latencia_s": round(time.perf_counter() - t0, 1)})

    return Starlette(
        routes=[Route("/", pagina), Route("/api/perguntar", perguntar, methods=["POST"])],
        lifespan=ciclo_de_vida,
    )


def main() -> None:
    import uvicorn

    porta = int(os.getenv("WEB_PORT", "8010"))
    print(f"NR Assistente em http://127.0.0.1:{porta}")
    uvicorn.run(criar_app(), host="127.0.0.1", port=porta, log_level="warning")


if __name__ == "__main__":
    main()
