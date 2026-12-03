"""Testa o grafo LangGraph com um LLM falso e roteiro fixo (sem chave de API)."""

import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import StructuredTool

from nr_assistente import quadros
from nr_assistente.agente import RESPOSTA_FORA, Rota, construir, ferramentas_usadas


class LLMFalso:
    """Imita o que o grafo usa de um chat model: roteador, bind_tools e ainvoke."""

    def __init__(self, rota, respostas):
        self.rota, self.respostas, self.recebido = rota, list(respostas), []

    def with_structured_output(self, schema, method=None):
        llm = self

        class Roteador:
            async def ainvoke(self, _):
                if isinstance(llm.rota, Exception):
                    raise llm.rota
                return Rota(rota=llm.rota)

        return Roteador()

    def bind_tools(self, _):
        return self

    async def ainvoke(self, mensagens):
        self.recebido.append(mensagens)
        return self.respostas.pop(0)


def _ferramentas(trechos):
    def dimensionar_cipa(grau_risco: int, numero_empregados: int) -> str:
        """CIPA."""
        return json.dumps(quadros.dimensionar_cipa(grau_risco, numero_empregados).para_dict())

    def buscar_trechos_nr(pergunta: str) -> str:
        """Busca."""
        return json.dumps(trechos)

    return [StructuredTool.from_function(dimensionar_cipa), StructuredTool.from_function(buscar_trechos_nr)]


async def _rodar(llm, pergunta, trechos=()):
    app = construir(_ferramentas(list(trechos)), llm)
    return await app.ainvoke({"messages": [HumanMessage(pergunta)]}, {"recursion_limit": 12})


@pytest.mark.anyio
async def test_calculo_passa_pela_ferramenta():
    chamada = AIMessage("", tool_calls=[{"name": "dimensionar_cipa", "id": "1",
                                         "args": {"grau_risco": 2, "numero_empregados": 120}}])
    llm = LLMFalso("calculo", [chamada, AIMessage("2 efetivos e 1 suplente.")])
    estado = await _rodar(llm, "CIPA grau 2 com 120?")
    tool_msg = next(m for m in estado["messages"] if isinstance(m, ToolMessage))
    assert json.loads(tool_msg.content)["efetivos"] == 2
    assert estado["messages"][-1].content == "2 efetivos e 1 suplente."
    assert ferramentas_usadas(estado["messages"])[0]["nome"] == "dimensionar_cipa"


@pytest.mark.anyio
async def test_norma_usa_trechos_no_prompt():
    trechos = [{"citacao": "NR-05, item 5.4.6 (p. 3)", "secao": "5.4", "texto": "mandato de um ano"}]
    llm = LLMFalso("norma", [AIMessage("Um ano [NR-05, item 5.4.6 (p. 3)].")])
    estado = await _rodar(llm, "Mandato da CIPA?", trechos)
    assert estado["rota"] == "norma" and estado["trechos"] == trechos
    prompt_usuario = llm.recebido[0][-1].content
    assert "[NR-05, item 5.4.6 (p. 3)]" in prompt_usuario and "mandato de um ano" in prompt_usuario


@pytest.mark.anyio
async def test_fora_de_escopo_nao_chama_llm():
    llm = LLMFalso("fora_escopo", [])
    estado = await _rodar(llm, "Receita de bolo?")
    assert estado["messages"][-1].content == RESPOSTA_FORA and llm.recebido == []


@pytest.mark.anyio
async def test_falha_do_roteador_cai_na_norma():
    llm = LLMFalso(ValueError("json inválido"), [AIMessage("não encontrei")])
    estado = await _rodar(llm, "?")
    assert estado["rota"] == "norma"


@pytest.fixture
def anyio_backend():
    return "asyncio"
