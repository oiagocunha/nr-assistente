"""Testa a API web com o grafo real e um LLM falso (sem chave de API nem servidor MCP)."""

import json
from contextlib import asynccontextmanager

from langchain_core.messages import AIMessage
from starlette.testclient import TestClient

from nr_assistente.agente import construir
from nr_assistente.web import criar_app
from tests.test_agente import LLMFalso, _ferramentas

TRECHOS = [{"citacao": "NR-05, item 5.4.6 (p. 3)", "secao": "5.4 Constituição", "texto": "mandato de um ano"}]


def _cliente(llm):
    @asynccontextmanager
    async def fabrica():
        yield construir(_ferramentas(TRECHOS), llm)

    return TestClient(criar_app(fabrica))


def test_pagina():
    with _cliente(LLMFalso("norma", [])) as c:
        r = c.get("/")
    assert r.status_code == 200 and "NR Assistente" in r.text


def test_calculo_devolve_ferramenta_com_resultado():
    chamada = AIMessage("", tool_calls=[{"name": "dimensionar_cipa", "id": "1",
                                         "args": {"grau_risco": 2, "numero_empregados": 120}}])
    llm = LLMFalso("calculo", [chamada, AIMessage("2 efetivos e 1 suplente.")])
    with _cliente(llm) as c:
        d = c.post("/api/perguntar", json={"pergunta": "CIPA grau 2 com 120?"}).json()
    assert d["rota"] == "calculo" and d["resposta"] == "2 efetivos e 1 suplente."
    [f] = d["ferramentas"]
    assert f["nome"] == "dimensionar_cipa" and f["args"]["numero_empregados"] == 120
    assert f["resultado"]["efetivos"] == 2 and f["resultado"]["suplentes"] == 1 and not f["erro"]


def test_norma_devolve_trechos():
    llm = LLMFalso("norma", [AIMessage("Um ano [NR-05, item 5.4.6 (p. 3)].")])
    with _cliente(llm) as c:
        d = c.post("/api/perguntar", json={"pergunta": "Mandato da CIPA?"}).json()
    assert d["rota"] == "norma" and d["ferramentas"] == []
    assert d["trechos"] == TRECHOS


def test_resposta_em_blocos_vira_texto():
    """A integração nativa do Gemini devolve o conteúdo como lista de blocos."""
    llm = LLMFalso("norma", [AIMessage([{"type": "text", "text": "Um ano."}])])
    with _cliente(llm) as c:
        d = c.post("/api/perguntar", json={"pergunta": "Mandato?"}).json()
    assert d["resposta"] == "Um ano."


def test_pergunta_vazia_ou_invalida():
    with _cliente(LLMFalso("norma", [])) as c:
        assert c.post("/api/perguntar", json={"pergunta": "  "}).status_code == 400
        assert c.post("/api/perguntar", json=["x"]).status_code == 400
        assert c.post("/api/perguntar", content="nao e json").status_code == 400
        assert c.post("/api/perguntar", content='{"pergunta": "não"}'.encode("latin-1")).status_code == 400
        assert c.post("/api/perguntar", json={"pergunta": "x" * 1001}).status_code == 400


def test_cota_esgotada_vira_503():
    class Esgotado(LLMFalso):
        async def ainvoke(self, mensagens):
            raise RuntimeError("429 RESOURCE_EXHAUSTED")

    with _cliente(Esgotado("norma", [])) as c:
        r = c.post("/api/perguntar", json={"pergunta": "Mandato?"})
    assert r.status_code == 503 and "cota" in r.json()["erro"]


def test_resultado_em_blocos_mcp():
    from nr_assistente.web import _resultado

    bloco = [{"type": "text", "text": json.dumps({"grau_risco": 2})}]
    assert _resultado(bloco) == {"grau_risco": 2}
    assert _resultado("Error: CNAE inválido") == "Error: CNAE inválido"
