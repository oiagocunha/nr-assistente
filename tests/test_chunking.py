import pytest

from nr_assistente.chunking import RODAPE, fatiar_todas
from nr_assistente.config import RAIZ


@pytest.fixture(scope="module")
def trechos():
    return fatiar_todas(RAIZ / "data" / "raw")


@pytest.fixture(scope="module")
def por_item(trechos):
    return {(t.nr, t.item): t for t in trechos}


def test_ids_unicos(trechos):
    assert len({t.id for t in trechos}) == len(trechos)


@pytest.mark.parametrize("nr, item, pagina, trecho_do_texto", [
    ("NR-05", "5.4.6", 3, "duração de um ano, permitida uma reeleição"),
    ("NR-05", "5.4.13", 4, "nomeará um representante"),
    ("NR-05", "5.9.2", 10, "prazo mínimo de 5 (cinco) anos"),
    ("NR-04", "4.3.7", 3, "quinze horas (tempo parcial)"),
    ("NR-04", "4.5.1.2", 4, "maior número de trabalhadores"),
    ("NR-06", "6.5.1", 2, "gratuitamente"),
    ("NR-05", "Anexo I 3.1", 12, "por canteiro de obras"),
    ("NR-06", "Anexo I A.1", 6, "Capacete"),
])
def test_itens_conhecidos(por_item, nr, item, pagina, trecho_do_texto):
    t = por_item[(nr, item)]
    assert t.pagina == pagina
    assert trecho_do_texto in t.texto


def test_item_inclui_alineas_e_quebra_de_pagina(por_item):
    # 6.5.1 começa na p. 2 e as alíneas continuam na p. 3
    texto = por_item[("NR-06", "6.5.1")].texto
    assert "a) adquirir" in texto and "NR-01" in texto


def test_sem_rodape_nem_titulos_de_secao(trechos):
    assert not any(RODAPE in t.texto for t in trechos)
    assert not any(t.item.count(".") == 1 and "Anexo" not in t.item for t in trechos)


def test_tabelas_ficam_fora_do_rag(trechos):
    # Anexos I e II da NR-04 e o Quadro I da NR-05 são servidos pelas ferramentas
    assert not any(t.nr == "NR-04" and t.item.startswith("Anexo") for t in trechos)
    assert not any("Organismos internacionais" in t.texto for t in trechos)
    assert not any("Suplentes" in t.texto and "Efetivos" in t.texto for t in trechos)


def test_secao_e_citacao(por_item):
    t = por_item[("NR-04", "4.5.1.2")]
    assert t.secao == "4.5 Dimensionamento"
    assert t.citacao == "NR-04, item 4.5.1.2 (p. 4)"
