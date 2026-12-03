"""Agente LangGraph.

    START -> rotear -> norma -------> END            (RAG com citação)
                    -> calculo <-> ferramentas -> END (tool calling via MCP)
                    -> fora_escopo -> END

O LLM nunca faz a conta: nos cálculos ele escolhe a ferramenta e explica o resultado.
"""

from __future__ import annotations

import json
import os
import sys
from contextlib import asynccontextmanager
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from pydantic import BaseModel, Field

from nr_assistente import config

PROMPT_ROTEADOR = """Classifique a última mensagem do usuário, sobre Segurança e Saúde no Trabalho:
- "calculo": pede dimensionamento de CIPA ou SESMT, grau de risco de um CNAE, ou quantos membros/profissionais são exigidos para um número de empregados.
- "norma": pergunta sobre o que a NR-04 (SESMT), a NR-05 (CIPA) ou a NR-06 (EPI) determinam: obrigações, prazos, definições, procedimentos.
- "fora_escopo": qualquer outro assunto, inclusive outras NRs (NR-01, NR-35 etc.)."""

PROMPT_NORMA = """Você responde dúvidas sobre a NR-04, a NR-05 e a NR-06 usando SOMENTE os trechos fornecidos.
Regras:
- Cite cada afirmação com a referência do trecho entre colchetes, ex.: [NR-05, item 5.4.6 (p. 3)].
- Se os trechos não respondem à pergunta, diga que não encontrou isso nas NR-04, 05 e 06 indexadas. Não complete com conhecimento próprio.
- Responda em português, de forma direta e curta."""

PROMPT_CALCULO = """Você é um assistente de SST para dimensionamento pelas NR-04 e NR-05.
Regras:
- Todo número de dimensionamento (grau de risco, integrantes da CIPA, profissionais do SESMT) deve vir de uma ferramenta. Nunca calcule nem estime de cabeça.
- Com CNAE, consulte o grau de risco primeiro. Se houver atividade principal e preponderante, consulte as duas e use o MAIOR grau.
- Se a atividade vier sem CNAE nem grau de risco, peça o CNAE; não adivinhe o código.
- Para hospitais, clínicas, ambulatórios e similares, use estabelecimento_de_saude=true no SESMT.
- Na resposta final, apresente os números, cite a fonte devolvida pela ferramenta (quadro/anexo e página) e as observações relevantes, de forma curta."""

RESPOSTA_FORA = (
    "Só consigo ajudar com a NR-04 (SESMT), a NR-05 (CIPA) e a NR-06 (EPI): dúvidas sobre o "
    "texto dessas normas e o dimensionamento de CIPA e SESMT."
)


class Estado(MessagesState):
    rota: str
    trechos: list[dict]


class Rota(BaseModel):
    rota: Literal["norma", "calculo", "fora_escopo"] = Field(description="categoria da pergunta")


def _ultima_pergunta(estado: Estado) -> str:
    return next(m.content for m in reversed(estado["messages"]) if isinstance(m, HumanMessage))


def _como_lista(bruto) -> list[dict]:
    """Normaliza o retorno de uma ferramenta MCP (texto JSON ou blocos de conteúdo)."""
    if isinstance(bruto, str):
        bruto = json.loads(bruto)
    if isinstance(bruto, dict):
        bruto = bruto.get("result", [bruto])
    saida = []
    for item in bruto:
        if isinstance(item, dict) and item.get("type") == "text":
            item = json.loads(item["text"])
        saida += item if isinstance(item, list) else [item]
    return saida


def construir(ferramentas: list, llm=None):
    llm = llm or config.chat()
    roteador = llm.with_structured_output(Rota, method="function_calling")
    llm_calculo = llm.bind_tools(ferramentas)
    busca = next(t for t in ferramentas if t.name == "buscar_trechos_nr")

    async def rotear(estado: Estado) -> dict:
        try:
            r = await roteador.ainvoke(
                [SystemMessage(PROMPT_ROTEADOR), HumanMessage(_ultima_pergunta(estado))]
            )
            return {"rota": r.rota}
        except Exception:  # resposta fora do schema: a busca na norma é o caminho mais seguro
            return {"rota": "norma"}

    async def norma(estado: Estado) -> dict:
        pergunta = _ultima_pergunta(estado)
        trechos = _como_lista(await busca.ainvoke({"pergunta": pergunta}))
        contexto = "\n\n".join(f"[{t['citacao']}] {t['secao']}\n{t['texto']}" for t in trechos)
        resposta = await llm.ainvoke([
            SystemMessage(PROMPT_NORMA),
            HumanMessage(f"Trechos:\n{contexto}\n\nPergunta: {pergunta}"),
        ])
        return {"messages": [resposta], "trechos": trechos}

    async def calculo(estado: Estado) -> dict:
        resposta = await llm_calculo.ainvoke([SystemMessage(PROMPT_CALCULO), *estado["messages"]])
        return {"messages": [resposta]}

    async def fora_escopo(estado: Estado) -> dict:
        return {"messages": [AIMessage(RESPOSTA_FORA)]}

    g = StateGraph(Estado)
    g.add_node("rotear", rotear)
    g.add_node("norma", norma)
    g.add_node("calculo", calculo)
    g.add_node("ferramentas", ToolNode(ferramentas))
    g.add_node("fora_escopo", fora_escopo)
    g.add_edge(START, "rotear")
    g.add_conditional_edges("rotear", lambda e: e["rota"],
                            {"norma": "norma", "calculo": "calculo", "fora_escopo": "fora_escopo"})
    g.add_conditional_edges("calculo", tools_condition, {"tools": "ferramentas", END: END})
    g.add_edge("ferramentas", "calculo")
    g.add_edge("norma", END)
    g.add_edge("fora_escopo", END)
    return g.compile()


@asynccontextmanager
async def sessao_mcp():
    """Sobe o servidor MCP (stdio) uma vez e devolve as ferramentas como tools do LangChain."""
    from langchain_mcp_adapters.client import MultiServerMCPClient
    from langchain_mcp_adapters.tools import load_mcp_tools

    cliente = MultiServerMCPClient({
        "nr": {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", "nr_assistente.mcp_server"],
            "cwd": str(config.RAIZ),
            "env": {**os.environ, "PYTHONIOENCODING": "utf-8"},
        }
    })
    async with cliente.session("nr") as sessao:
        yield await load_mcp_tools(sessao)


@asynccontextmanager
async def agente(llm=None):
    async with sessao_mcp() as ferramentas:
        yield construir(ferramentas, llm)


def ferramentas_usadas(mensagens) -> list[dict]:
    return [
        {"nome": c["name"], "args": c["args"]}
        for m in mensagens if isinstance(m, AIMessage) for c in (m.tool_calls or [])
    ]
