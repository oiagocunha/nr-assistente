"""Indexa os trechos das NRs no Qdrant.

Uso: python -m nr_assistente.ingest
"""

from __future__ import annotations

import time

from nr_assistente import config
from nr_assistente.busca import embed
from nr_assistente.chunking import fatiar_todas
from nr_assistente.vectorstore import Qdrant, id_ponto


def main() -> None:
    cfg = config.carregar()
    inicio = time.perf_counter()
    trechos = fatiar_todas(config.RAIZ / "data" / "raw")
    print(f"{len(trechos)} trechos (NR-04, NR-05, NR-06). Gerando embeddings com {cfg.embedding_model}...")
    vetores = embed([t.texto_para_indexar() for t in trechos])

    loja = Qdrant(cfg.qdrant_url, cfg.colecao)
    loja.recriar(dimensao=len(vetores[0]))
    pontos = [
        {"id": id_ponto(t.id), "vector": v, "payload": t.para_dict()}
        for t, v in zip(trechos, vetores)
    ]
    for i in range(0, len(pontos), 64):
        loja.inserir(pontos[i:i + 64])
    print(f"Coleção '{cfg.colecao}': {loja.contar()} pontos, dimensão {len(vetores[0])}, "
          f"{time.perf_counter() - inicio:.1f}s")


if __name__ == "__main__":
    main()
