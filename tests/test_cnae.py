from collections import Counter

import pytest

from nr_assistente.cnae import consultar, normalizar, tabela
from nr_assistente.config import RAIZ
from nr_assistente.pdf_tabelas import extrair_cnae


def test_tabela_tem_todas_as_classes_cnae_2():
    # A CNAE 2.0 tem 673 classes; todas aparecem no Anexo I da NR-04.
    assert len(tabela()) == 673
    assert set(Counter(r["grau_risco"] for r in tabela().values())) == {1, 2, 3, 4}


def test_csv_reproduz_extracao_do_pdf():
    extraido = {c: g for c, _, g, _ in extrair_cnae(RAIZ / "data" / "raw" / "nr-04.pdf")}
    assert extraido == {c: r["grau_risco"] for c, r in tabela().items()}


@pytest.mark.parametrize("entrada", ["62.01-5", "6201-5", "62015", "6201-5/01", "6201501", "6201"])
def test_normalizar_formatos(entrada):
    assert normalizar(entrada) == "62.01-5"


@pytest.mark.parametrize("codigo, grau", [
    ("62.01-5", 2),   # desenvolvimento de software sob encomenda
    ("41.20-4", 3),   # construção de edifícios
    ("86.10-1", 3),   # atendimento hospitalar
    ("47.11-3", 2),   # varejo, hipermercados e supermercados
    ("08.91-6", 4),   # extração de minerais para adubos
    ("32.50-7", 3),   # grau "colado" ao texto no PDF
    ("87.20-4", 1),   # vizinho de uma linha de grupo com grau impresso
    ("69.20-6", 1),   # contabilidade
])
def test_graus_conhecidos(codigo, grau):
    assert consultar(codigo)["grau_risco"] == grau


@pytest.mark.parametrize("ruim", ["", "12", "abc", "00.00-0"])
def test_cnae_invalido(ruim):
    with pytest.raises(ValueError):
        consultar(ruim)
