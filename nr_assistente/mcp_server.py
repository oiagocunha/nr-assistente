"""Servidor MCP com as ferramentas do assistente (transporte stdio).

Qualquer cliente MCP (o agente LangGraph deste projeto, Claude Desktop, Cursor...)
pode usar os cálculos determinísticos e a busca nas NRs.

Uso: python -m nr_assistente.mcp_server
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from nr_assistente import busca, cnae, quadros

mcp = FastMCP(
    "nr-assistente",
    instructions=(
        "Ferramentas para NR-04 (SESMT), NR-05 (CIPA) e NR-06 (EPI). Os cálculos de "
        "dimensionamento são feitos por código a partir dos quadros oficiais; não estime "
        "números de cabeça."
    ),
    log_level="WARNING",
)


@mcp.tool()
def consultar_grau_risco(cnae_codigo: str) -> dict:
    """Retorna o grau de risco (1 a 4) de uma atividade pelo código CNAE, conforme o
    Anexo I da NR-04. Aceita classe ou subclasse (ex.: '62.01-5', '6201-5/01').
    Para o SESMT, use o MAIOR grau entre a atividade principal (CNPJ) e a preponderante."""
    return cnae.consultar(cnae_codigo)


@mcp.tool()
def dimensionar_cipa(grau_risco: int, numero_empregados: int) -> dict:
    """Calcula o número de integrantes efetivos e suplentes da CIPA pelo Quadro I da
    NR-05, a partir do grau de risco (1 a 4) e do número de empregados do estabelecimento."""
    return quadros.dimensionar_cipa(grau_risco, numero_empregados).para_dict()


@mcp.tool()
def dimensionar_sesmt(
    grau_risco: int, numero_trabalhadores: int, estabelecimento_de_saude: bool = False
) -> dict:
    """Calcula a composição mínima do SESMT pelo Anexo II da NR-04 (técnicos e
    engenheiros de segurança, auxiliar/técnico de enfermagem, enfermeiro e médico do
    trabalho), indicando tempo integral e parcial. Marque estabelecimento_de_saude=True
    para hospitais, ambulatórios, maternidades, casas de saúde e repouso e clínicas."""
    return quadros.dimensionar_sesmt(
        grau_risco, numero_trabalhadores, estabelecimento_de_saude
    ).para_dict()


@mcp.tool()
def buscar_trechos_nr(pergunta: str, nr: str | None = None) -> list[dict]:
    """Busca trechos do texto oficial das NR-04, NR-05 e NR-06. Cada trecho traz NR,
    item, página e texto, para citação. Use nr='NR-05' (por exemplo) para restringir."""
    return [
        {k: t[k] for k in ("citacao", "secao", "texto", "score")}
        for t in busca.buscar(pergunta, k=5, nr=nr)
    ]


if __name__ == "__main__":
    mcp.run()
