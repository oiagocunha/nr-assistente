"""Consulta do grau de risco por CNAE (NR-04, Anexo I)."""

from __future__ import annotations

import csv
import re
from functools import lru_cache

from nr_assistente.config import RAIZ

CSV = RAIZ / "data" / "processed" / "cnae_grau_risco.csv"


@lru_cache(maxsize=1)
def tabela() -> dict[str, dict]:
    with CSV.open(encoding="utf-8") as f:
        return {
            linha["cnae"]: {
                "cnae": linha["cnae"],
                "denominacao": linha["denominacao"],
                "grau_risco": int(linha["grau_risco"]),
                "pagina_pdf": int(linha["pagina_pdf"]),
            }
            for linha in csv.DictReader(f)
        }


def normalizar(codigo: str) -> str:
    """Aceita classe ou subclasse em vários formatos e devolve a classe 'NN.NN-N'.

    Exemplos aceitos: '62.01-5', '6201-5', '62015', '6201-5/01', '6201501', '6201'.
    O Anexo I lista classes (5 dígitos); a subclasse (7 dígitos) é reduzida à classe.
    """
    digitos = re.sub(r"\D", "", codigo or "")
    if len(digitos) == 4:
        candidatos = [c for c in tabela() if c.replace(".", "").replace("-", "")[:4] == digitos]
        if len(candidatos) == 1:
            return candidatos[0]
    if len(digitos) < 5:
        raise ValueError(f"CNAE inválido: {codigo!r}. Informe a classe, ex.: 62.01-5 ou 6201-5/01")
    d = digitos[:5]
    return f"{d[:2]}.{d[2:4]}-{d[4]}"


def consultar(codigo: str) -> dict:
    classe = normalizar(codigo)
    registro = tabela().get(classe)
    if registro is None:
        raise ValueError(f"CNAE {classe} não encontrado no Anexo I da NR-04")
    return {
        **registro,
        "fonte": f"NR-04, Anexo I (PDF oficial, p. {registro['pagina_pdf']})",
    }
