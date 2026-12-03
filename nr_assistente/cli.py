"""Pergunte pelo terminal.

Uso:
  python -m nr_assistente.cli "Quantos membros tem a CIPA de uma empresa grau 3 com 120 empregados?"
  python -m nr_assistente.cli          (modo interativo)
"""

from __future__ import annotations

import asyncio
import sys

from langchain_core.messages import HumanMessage

from nr_assistente import config
from nr_assistente.agente import agente, ferramentas_usadas


async def responder(app, pergunta: str) -> None:
    estado = await app.ainvoke(
        {"messages": [HumanMessage(pergunta)]},
        config={"callbacks": config.callbacks(), "recursion_limit": 12},
    )
    print(f"\n[rota: {estado['rota']}]", end="")
    if usadas := ferramentas_usadas(estado["messages"]):
        print(" [ferramentas: " + ", ".join(f"{u['nome']}({u['args']})" for u in usadas) + "]", end="")
    # A integração nativa do Gemini devolve o conteúdo como lista de blocos; .text junta o texto.
    print("\n\n" + str(estado["messages"][-1].text) + "\n")


async def main() -> None:
    async with agente() as app:
        if len(sys.argv) > 1:
            await responder(app, " ".join(sys.argv[1:]))
        else:
            while (pergunta := input("Pergunta (vazio para sair): ").strip()):
                await responder(app, pergunta)
    config.finalizar_tracing()


if __name__ == "__main__":
    asyncio.run(main())
