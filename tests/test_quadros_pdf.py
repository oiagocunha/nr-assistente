"""Confere a transcrição dos quadros contra a grade lida direto do PDF oficial."""

import pymupdf
import pytest

from nr_assistente.config import RAIZ
from nr_assistente.pdf_tabelas import grade
from nr_assistente.quadros import (
    CIPA_ACRESCIMO, CIPA_EFETIVOS, CIPA_SUPLENTES, PROFISSIONAIS, SESMT,
)

RAW = RAIZ / "data" / "raw"


def _num(celula: str) -> int:
    return int(celula) if celula.strip() else 0


def test_quadro_i_nr05_confere_com_pdf():
    page = pymupdf.open(str(RAW / "nr-05.pdf"))[10]
    linhas = [l for l in grade(page) if len(l) == 16 and l[1] in ("Efetivos", "Suplentes")]
    assert len(linhas) == 8, "esperava 4 graus x (efetivos, suplentes)"
    for i, grau in enumerate((1, 2, 3, 4)):
        ef, sup = linhas[2 * i], linhas[2 * i + 1]
        assert tuple(_num(c) for c in ef[2:15]) == CIPA_EFETIVOS[grau]
        assert tuple(_num(c) for c in sup[2:15]) == CIPA_SUPLENTES[grau]
        assert (_num(ef[15]), _num(sup[15])) == CIPA_ACRESCIMO[grau]


def test_anexo_ii_nr04_confere_com_pdf():
    page = pymupdf.open(str(RAW / "nr-04.pdf"))[30]
    linhas = [l for l in grade(page) if len(l) == 10 and l[1].split(" ")[0] in
              ("Técnico", "Engenheiro", "Aux./Tec.", "Enfermeiro", "Médico")]
    assert len(linhas) == 20, "esperava 4 graus x 5 profissionais"
    ordem = list(PROFISSIONAIS)
    for i, linha in enumerate(linhas):
        grau, prof = 1 + i // 5, ordem[i % 5]
        assert tuple(c.strip() for c in linha[2:10]) == SESMT[grau][prof], (grau, prof)


@pytest.mark.parametrize("pdf, pagina, titulo", [
    ("nr-05.pdf", 10, "Quadro I – Dimensionamento da CIPA"),
    ("nr-04.pdf", 29, "DIMENSIONAMENTO DO SESMT"),
])
def test_paginas_dos_quadros(pdf, pagina, titulo):
    assert titulo in pymupdf.open(str(RAW / pdf))[pagina].get_text()
