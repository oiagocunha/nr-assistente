"""Avalia só a recuperação (sem LLM): o item esperado aparece entre os k primeiros trechos?

Uso: python -m eval.avaliar_busca
"""

from __future__ import annotations

from pathlib import Path

import yaml

from nr_assistente.busca import buscar

PASTA = Path(__file__).parent


def acerto(trechos: list[dict], itens: list[str], k: int) -> bool:
    achados = [t["item"].removeprefix("Anexo I ") for t in trechos[:k]]
    return all(any(a == i or a.startswith(i + ".") for a in achados) for i in itens)


def main() -> None:
    perguntas = [q for q in yaml.safe_load((PASTA / "golden.yaml").read_text(encoding="utf-8"))
                 if q.get("itens")]
    ks = (1, 3, 5)
    acertos = {k: 0 for k in ks}
    for q in perguntas:
        trechos = buscar(q["pergunta"], k=max(ks))
        marcas = []
        for k in ks:
            ok = acerto(trechos, q["itens"], k)
            acertos[k] += ok
            marcas.append(f"@{k}={'ok' if ok else '--'}")
        print(f"{q['id']} {' '.join(marcas)}  top3: {[t['citacao'] for t in trechos[:3]]}")
    n = len(perguntas)
    print("\n" + " | ".join(f"hit@{k}: {acertos[k]}/{n} ({100 * acertos[k] / n:.0f}%)" for k in ks))


if __name__ == "__main__":
    main()
