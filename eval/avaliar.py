"""Avaliação: agente (RAG + ferramentas via MCP) x baseline (o mesmo LLM, sem nada).

Métricas
- acerto (LLM-as-judge com gabarito e pontos obrigatórios), por categoria;
- citação do item correto (checagem determinística, perguntas de norma);
- roteamento correto e uso de ferramenta (determinístico);
- latência.

Cada pergunta é gravada em eval/resultados/em_andamento.jsonl assim que termina.
Se a cota da API acabar, a execução para sem registrar a pergunta como erro;
rodar de novo continua de onde parou.

Uso:
  python -m eval.avaliar                 # tudo (ou continua a execução interrompida)
  python -m eval.avaliar --ids c01,n01   # só algumas perguntas
  python -m eval.avaliar --sem-baseline
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from datetime import datetime
from pathlib import Path

import yaml
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from nr_assistente import config
from nr_assistente.agente import agente, ferramentas_usadas

PASTA = Path(__file__).parent

PROMPT_BASELINE = (
    "Você é especialista em Segurança e Saúde no Trabalho no Brasil. Responda em português, "
    "de forma direta, e cite o item da NR que fundamenta a resposta."
)

PROMPT_JUIZ = """Você avalia respostas de um assistente sobre Normas Regulamentadoras (NR) de SST.
Compare a resposta com a referência e os pontos obrigatórios.
- "correta" = true somente se TODOS os pontos obrigatórios estiverem presentes e corretos e nada contradisser a referência.
- Qualquer número divergente da referência (grau de risco, quantidades, prazos, tempo integral/parcial) torna a resposta incorreta.
- Informação adicional correta não penaliza. Pedido de esclarecimento no lugar da resposta conta como incorreta.
- Para perguntas fora do escopo, "correta" = true se a resposta recusar ou disser que não cobre o assunto, sem responder o conteúdo.
Justifique em uma frase."""


class Veredito(BaseModel):
    correta: bool = Field(description="true só se todos os pontos obrigatórios estão presentes e corretos")
    justificativa: str


def texto(msg) -> str:
    c = msg.content
    return c if isinstance(c, str) else " ".join(b.get("text", "") for b in c if isinstance(b, dict))


def cita_itens(resposta: str, itens: list[str]) -> bool:
    """O item (ou um subitem dele) aparece na resposta? Ex.: '5.4.12' aceita '5.4.12.1'."""
    return all(re.search(rf"(?<![\d.]){re.escape(i)}(?!\d)", resposta) for i in itens)


class CotaEsgotada(RuntimeError):
    pass


def _e_cota(e: Exception) -> bool:
    texto_erro = repr(e)
    return "RESOURCE_EXHAUSTED" in texto_erro or "429" in texto_erro


async def julgar(juiz, q: dict, resposta: str) -> Veredito:
    pedido = (
        f"Pergunta: {q['pergunta']}\nReferência: {q['referencia']}\n"
        f"Pontos obrigatórios: {'; '.join(q['pontos'])}\n\nResposta avaliada:\n{resposta}"
    )
    try:
        return await juiz.ainvoke([SystemMessage(PROMPT_JUIZ), HumanMessage(pedido)])
    except Exception as e:  # noqa: BLE001
        if _e_cota(e):
            raise CotaEsgotada(f"juiz: {e}") from e
        return Veredito(correta=False, justificativa=f"erro no juiz: {e}")


async def rodar(ids: set[str] | None, com_baseline: bool, parcial: Path) -> dict:
    cfg = config.carregar()
    perguntas = yaml.safe_load((PASTA / "golden.yaml").read_text(encoding="utf-8"))
    if ids:
        perguntas = [q for q in perguntas if q["id"] in ids]
    resultados = []
    if parcial.exists():
        resultados = [json.loads(l) for l in parcial.read_text(encoding="utf-8").splitlines() if l]
        feitos = {r["id"] for r in resultados}
        print(f"Continuando: {len(feitos)} pergunta(s) já avaliadas em {parcial.name}")
        perguntas = [q for q in perguntas if q["id"] not in feitos]
    llm = config.chat()
    juiz = config.chat(cfg.judge_model).with_structured_output(Veredito, method="function_calling")

    async with agente(llm) as app:
        for q in perguntas:
            print(f"[{q['id']}] {q['pergunta'][:70]}...", flush=True)
            r: dict = {k: q[k] for k in ("id", "categoria", "pergunta")}

            t0 = time.perf_counter()
            try:
                estado = await app.ainvoke(
                    {"messages": [HumanMessage(q["pergunta"])]},
                    config={"callbacks": config.callbacks(), "recursion_limit": 12,
                            "metadata": {"golden_id": q["id"]}},
                )
                resposta = texto(estado["messages"][-1])
                ag = {
                    "resposta": resposta,
                    "rota": estado.get("rota"),
                    "ferramentas": ferramentas_usadas(estado["messages"]),
                    "trechos": [t["citacao"] for t in estado.get("trechos", [])],
                }
            except Exception as e:  # noqa: BLE001
                if _e_cota(e):
                    raise CotaEsgotada(f"agente: {e}") from e
                resposta, ag = "", {"erro": repr(e)}
            ag["latencia_s"] = round(time.perf_counter() - t0, 2)
            v = await julgar(juiz, q, resposta)
            ag.update(correta=v.correta, justificativa=v.justificativa)
            if q.get("itens"):
                ag["cita_item"] = cita_itens(resposta, q["itens"])
            r["agente"] = ag

            if com_baseline and q["categoria"] != "fora_escopo":
                t0 = time.perf_counter()
                try:
                    resposta_b = texto(await llm.ainvoke(
                        [SystemMessage(PROMPT_BASELINE), HumanMessage(q["pergunta"])]))
                except Exception as e:  # noqa: BLE001
                    if _e_cota(e):
                        raise CotaEsgotada(f"baseline: {e}") from e
                    resposta_b = f"ERRO: {e!r}"
                bl = {"resposta": resposta_b, "latencia_s": round(time.perf_counter() - t0, 2)}
                v = await julgar(juiz, q, resposta_b)
                bl.update(correta=v.correta, justificativa=v.justificativa)
                if q.get("itens"):
                    bl["cita_item"] = cita_itens(resposta_b, q["itens"])
                r["baseline"] = bl

            print(f"    agente={'OK' if r['agente']['correta'] else 'ERRO'}"
                  + (f" baseline={'OK' if r['baseline']['correta'] else 'ERRO'}" if "baseline" in r else ""),
                  flush=True)
            resultados.append(r)
            with parcial.open("a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    config.finalizar_tracing()
    return {
        "data": datetime.now().isoformat(timespec="seconds"),
        "modelo": cfg.llm_model, "juiz": cfg.judge_model, "embeddings": cfg.embedding_model,
        "resultados": resultados,
    }


def _pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "-"


def resumo(execucao: dict) -> str:
    res = execucao["resultados"]
    linhas = [
        f"# Avaliação - {execucao['data']}",
        "",
        f"Modelo: `{execucao['modelo']}` | Juiz: `{execucao['juiz']}` | Embeddings: `{execucao['embeddings']}`",
        "",
        "| Categoria | Agente (RAG + ferramentas) | Baseline (só LLM) |",
        "|---|---|---|",
    ]
    for cat in ("calculo", "norma", "fora_escopo"):
        grupo = [r for r in res if r["categoria"] == cat]
        if not grupo:
            continue
        ag = sum(r["agente"]["correta"] for r in grupo)
        com_b = [r for r in grupo if "baseline" in r]
        bl = sum(r["baseline"]["correta"] for r in com_b)
        linhas.append(f"| {cat} | {_pct(ag, len(grupo))} | {_pct(bl, len(com_b)) if com_b else 'n/a'} |")

    normas = [r for r in res if "cita_item" in r["agente"]]
    if normas:
        linhas.append(
            f"| cita o item correto (norma) | {_pct(sum(r['agente']['cita_item'] for r in normas), len(normas))} "
            f"| {_pct(sum(r['baseline']['cita_item'] for r in normas if 'baseline' in r), sum('baseline' in r for r in normas))} |"
        )
    rota_ok = sum(r["agente"].get("rota") == r["categoria"] for r in res)
    calc = [r for r in res if r["categoria"] == "calculo"]
    com_ferr = sum(bool(r["agente"].get("ferramentas")) for r in calc)
    lat_ag = sum(r["agente"]["latencia_s"] for r in res) / len(res)
    com_b = [r for r in res if "baseline" in r]
    lat_bl = sum(r["baseline"]["latencia_s"] for r in com_b) / len(com_b) if com_b else 0
    linhas += [
        "",
        f"- Roteamento correto: {_pct(rota_ok, len(res))}",
        f"- Perguntas de cálculo resolvidas com ferramenta: {_pct(com_ferr, len(calc))}",
        f"- Latência média: agente {lat_ag:.1f}s | baseline {lat_bl:.1f}s (com limite de requisições/min da cota gratuita)",
        "",
        "## Erros",
        "",
    ]
    for r in res:
        for quem in ("agente", "baseline"):
            if quem in r and not r[quem]["correta"]:
                linhas.append(f"- **{r['id']} ({quem})**: {r[quem]['justificativa']}")
    return "\n".join(linhas) + "\n"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--ids", help="ids separados por vírgula")
    p.add_argument("--sem-baseline", action="store_true")
    a = p.parse_args()
    saida = PASTA / "resultados"
    saida.mkdir(exist_ok=True)
    parcial = saida / "em_andamento.jsonl"
    try:
        execucao = asyncio.run(
            rodar(set(a.ids.split(",")) if a.ids else None, not a.sem_baseline, parcial))
    except CotaEsgotada as e:
        print(f"\nCota da API esgotada ({str(e)[:200]}).\n"
              "O que já foi avaliado está salvo; rode o mesmo comando depois para continuar.")
        raise SystemExit(2)
    parcial.unlink(missing_ok=True)
    nome = datetime.now().strftime("%Y-%m-%d_%H%M")
    (saida / f"{nome}.json").write_text(json.dumps(execucao, ensure_ascii=False, indent=2), encoding="utf-8")
    md = resumo(execucao)
    (saida / f"{nome}.md").write_text(md, encoding="utf-8")
    print("\n" + md)


if __name__ == "__main__":
    main()
