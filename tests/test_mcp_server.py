"""O servidor MCP expõe as ferramentas e devolve os mesmos números do módulo de quadros."""

import json

import pytest

from nr_assistente.mcp_server import mcp


def _conteudo(resultado) -> dict:
    # FastMCP.call_tool devolve (blocos de conteúdo, saída estruturada) nas versões recentes
    blocos = resultado[0] if isinstance(resultado, tuple) else resultado
    return json.loads(blocos[0].text)


@pytest.mark.anyio
async def test_lista_ferramentas():
    nomes = {t.name for t in await mcp.list_tools()}
    assert nomes == {"consultar_grau_risco", "dimensionar_cipa", "dimensionar_sesmt", "buscar_trechos_nr"}


@pytest.mark.anyio
async def test_schema_tem_tipos():
    ferramentas = {t.name: t for t in await mcp.list_tools()}
    props = ferramentas["dimensionar_sesmt"].inputSchema["properties"]
    assert props["grau_risco"]["type"] == "integer"
    assert props["estabelecimento_de_saude"]["type"] == "boolean"


@pytest.mark.anyio
async def test_chamada_cipa():
    r = _conteudo(await mcp.call_tool("dimensionar_cipa", {"grau_risco": 2, "numero_empregados": 120}))
    assert (r["efetivos"], r["suplentes"]) == (2, 1)


@pytest.mark.anyio
async def test_chamada_cnae():
    r = _conteudo(await mcp.call_tool("consultar_grau_risco", {"cnae_codigo": "6201-5/01"}))
    assert r["grau_risco"] == 2 and r["cnae"] == "62.01-5"


@pytest.fixture
def anyio_backend():
    return "asyncio"
