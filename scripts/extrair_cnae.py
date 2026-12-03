"""Gera data/processed/cnae_grau_risco.csv a partir do Anexo I da NR-04 (PDF oficial).

Uso: python -m scripts.extrair_cnae
"""

import csv

from nr_assistente.config import RAIZ
from nr_assistente.pdf_tabelas import extrair_cnae

PDF = RAIZ / "data" / "raw" / "nr-04.pdf"
SAIDA = RAIZ / "data" / "processed" / "cnae_grau_risco.csv"


def main() -> None:
    registros = extrair_cnae(PDF)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    with SAIDA.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["cnae", "denominacao", "grau_risco", "pagina_pdf"])
        w.writerows(registros)
    print(f"{len(registros)} classes CNAE gravadas em {SAIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
