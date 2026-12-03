"""Cliente mínimo da API REST do Qdrant (sem gRPC).

Só o que o projeto usa: recriar coleção, inserir pontos, buscar por vetor e
filtrar por payload.
"""

from __future__ import annotations

import uuid

import httpx


def id_ponto(chave: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chave))


class Qdrant:
    def __init__(self, url: str, colecao: str, timeout: float = 30.0):
        self.colecao = colecao
        self.http = httpx.Client(base_url=url.rstrip("/"), timeout=timeout)

    def _req(self, metodo: str, caminho: str, **kwargs) -> dict:
        r = self.http.request(metodo, caminho, **kwargs)
        if r.status_code >= 400:
            raise RuntimeError(f"Qdrant {metodo} {caminho} -> {r.status_code}: {r.text[:300]}")
        return r.json()

    def recriar(self, dimensao: int) -> None:
        c = self.colecao
        if self.http.get(f"/collections/{c}/exists").json()["result"]["exists"]:
            self._req("DELETE", f"/collections/{c}")
        self._req("PUT", f"/collections/{c}",
                  json={"vectors": {"size": dimensao, "distance": "Cosine"}})
        for campo in ("nr", "item"):
            self._req("PUT", f"/collections/{c}/index?wait=true",
                      json={"field_name": campo, "field_schema": "keyword"})

    def inserir(self, pontos: list[dict]) -> None:
        self._req("PUT", f"/collections/{self.colecao}/points?wait=true", json={"points": pontos})

    @staticmethod
    def _filtro(**igual: str | None) -> dict | None:
        must = [{"key": k, "match": {"value": v}} for k, v in igual.items() if v]
        return {"must": must} if must else None

    def buscar(self, vetor: list[float], limite: int = 5, nr: str | None = None) -> list[dict]:
        corpo = {"query": vetor, "limit": limite, "with_payload": True}
        if filtro := self._filtro(nr=nr):
            corpo["filter"] = filtro
        pontos = self._req("POST", f"/collections/{self.colecao}/points/query", json=corpo)
        return [{**p["payload"], "score": round(p["score"], 4)} for p in pontos["result"]["points"]]

    def por_item(self, item: str, nr: str | None = None) -> list[dict]:
        corpo = {"filter": self._filtro(item=item, nr=nr), "limit": 5, "with_payload": True}
        pontos = self._req("POST", f"/collections/{self.colecao}/points/scroll", json=corpo)
        return [{**p["payload"], "score": 1.0} for p in pontos["result"]["points"]]

    def contar(self) -> int:
        r = self._req("POST", f"/collections/{self.colecao}/points/count", json={"exact": True})
        return r["result"]["count"]
