"""O gabarito (feito à mão) e as ferramentas têm de concordar."""

from pathlib import Path

import pytest
import yaml

from nr_assistente.cnae import consultar
from nr_assistente.quadros import dimensionar_cipa, dimensionar_sesmt

GOLDEN = yaml.safe_load((Path(__file__).parent.parent / "eval" / "golden.yaml").read_text(encoding="utf-8"))
CALCULOS = [q for q in GOLDEN if q["categoria"] == "calculo"]


def test_ids_unicos_e_categorias():
    assert len({q["id"] for q in GOLDEN}) == len(GOLDEN)
    assert {q["categoria"] for q in GOLDEN} == {"calculo", "norma", "fora_escopo"}


@pytest.mark.parametrize("q", CALCULOS, ids=[q["id"] for q in CALCULOS])
def test_gabarito_de_calculo_confere_com_ferramentas(q):
    esp = q["esperado"]
    if "cnae" in esp:
        assert consultar(esp["cnae"])["grau_risco"] == esp["grau"]
    if "cipa" in esp:
        r = dimensionar_cipa(esp["grau"], esp["cipa"]["n"])
        assert (r.efetivos, r.suplentes) == (esp["cipa"]["efetivos"], esp["cipa"]["suplentes"])
    if "sesmt" in esp:
        s = esp["sesmt"]
        r = dimensionar_sesmt(esp["grau"], s["n"], s.get("saude", False))
        assert {p["codigo"]: p["total"] for p in r.profissionais} == s["totais"]
