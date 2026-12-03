"""Casos calculados à mão a partir das imagens dos quadros oficiais."""

import pytest

from nr_assistente.quadros import dimensionar_cipa, dimensionar_sesmt, grupos_acima_de_5000


def _prof(resultado, codigo):
    return next((p for p in resultado.profissionais if p["codigo"] == codigo), None)


# ----------------------------------------------------------------------- CIPA
@pytest.mark.parametrize(
    "grau, empregados, efetivos, suplentes",
    [
        (2, 120, 2, 1),      # software sob encomenda, faixa 101-120
        (3, 300, 4, 2),      # construção de edifícios, faixa 141-300
        (4, 45, 2, 1),       # faixa 30-50
        (1, 25, 0, 0),       # GR1 só entra a partir de 81
        (1, 80, 0, 0),
        (1, 81, 1, 1),
        (3, 19, 0, 0),       # fronteira 19/20
        (3, 20, 1, 1),
        (4, 10000, 13, 10),  # fim da última faixa
    ],
)
def test_cipa_faixas(grau, empregados, efetivos, suplentes):
    r = dimensionar_cipa(grau, empregados)
    assert (r.efetivos, r.suplentes) == (efetivos, suplentes)


def test_cipa_acima_de_10000_grupos_completos():
    # GR2, 15.000: 5.000 excedentes = 2 grupos de 2.500 -> 10+2 efetivos, 8+2 suplentes
    r = dimensionar_cipa(2, 15000)
    assert (r.efetivos, r.suplentes, r.grupos_adicionais) == (12, 10, 2)
    # 12.499: só 0 grupos completos
    assert dimensionar_cipa(3, 12499).efetivos == 12
    assert dimensionar_cipa(3, 12500).efetivos == 14


def test_cipa_nao_enquadrada_orienta_representante():
    r = dimensionar_cipa(1, 25)
    assert any("5.4.13" in o for o in r.observacoes)


@pytest.mark.parametrize("grau, n", [(0, 10), (5, 10), (2, -1)])
def test_cipa_entrada_invalida(grau, n):
    with pytest.raises(ValueError):
        dimensionar_cipa(grau, n)


# ---------------------------------------------------------------------- SESMT
def test_sesmt_abaixo_de_50_nao_obrigatorio():
    r = dimensionar_sesmt(4, 45)
    assert not r.obrigatorio and r.profissionais == []


def test_sesmt_gr2_600():
    r = dimensionar_sesmt(2, 600)
    assert [p["codigo"] for p in r.profissionais] == ["tecnico_seguranca"]
    assert _prof(r, "tecnico_seguranca")["tempo_integral"] == 1


def test_sesmt_gr4_3000():
    r = dimensionar_sesmt(4, 3000)
    totais = {p["codigo"]: p["total"] for p in r.profissionais}
    assert totais == {
        "tecnico_seguranca": 8, "engenheiro_seguranca": 2, "aux_tec_enfermagem": 1,
        "enfermeiro": 1, "medico": 2,
    }


def test_sesmt_hospital_800_enfermeiro_integral():
    # GR3, 501-1000: 3 técnicos, 1* engenheiro, 1* médico; hospital > 500 -> enfermeiro integral
    r = dimensionar_sesmt(3, 800, estabelecimento_de_saude=True)
    assert _prof(r, "tecnico_seguranca")["tempo_integral"] == 3
    assert _prof(r, "engenheiro_seguranca")["tempo_parcial"] == 1
    assert _prof(r, "medico")["tempo_parcial"] == 1
    assert _prof(r, "enfermeiro")["tempo_integral"] == 1
    assert _prof(r, "aux_tec_enfermagem") is None


def test_sesmt_gr1_2500_parcial_e_substituivel():
    # GR1, 2.001-3.500: técnico 1, engenheiro 1*, aux/téc 1***, médico 1*
    r = dimensionar_sesmt(1, 2500)
    assert _prof(r, "engenheiro_seguranca")["tempo_parcial"] == 1
    assert _prof(r, "aux_tec_enfermagem")["substituivel_por_enfermeiro_parcial"] == 1
    assert any("(***)" in o for o in r.observacoes)


@pytest.mark.parametrize(
    "n, grupos",
    [(5000, 0), (7000, 0), (7001, 1), (9000, 1), (9500, 1), (11000, 1), (11001, 2), (13000, 2)],
)
def test_grupos_acima_de_5000(n, grupos):
    assert grupos_acima_de_5000(n) == grupos


def test_sesmt_gr3_9500():
    # base 3.501-5.000 (8, 2, 1, 1, 2) + 1 grupo (3, 1, 1, -, 1)
    r = dimensionar_sesmt(3, 9500)
    totais = {p["codigo"]: p["total"] for p in r.profissionais}
    assert totais == {
        "tecnico_seguranca": 11, "engenheiro_seguranca": 3, "aux_tec_enfermagem": 2,
        "enfermeiro": 1, "medico": 3,
    }


def test_sesmt_gr1_7500_mistura_integral_e_parcial():
    # base GR1 3.501-5.000: téc 2, eng 1, aux 1, enf 1*, méd 1; +1 grupo: téc 1, eng 1*, aux 1, méd 1*
    r = dimensionar_sesmt(1, 7500)
    eng = _prof(r, "engenheiro_seguranca")
    med = _prof(r, "medico")
    assert (eng["tempo_integral"], eng["tempo_parcial"]) == (1, 1)
    assert (med["tempo_integral"], med["tempo_parcial"]) == (1, 1)
    assert _prof(r, "tecnico_seguranca")["total"] == 3
    assert _prof(r, "enfermeiro")["tempo_parcial"] == 1
