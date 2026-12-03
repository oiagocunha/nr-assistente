from eval.avaliar import cita_itens, resumo


def test_cita_itens_aceita_subitem_e_rejeita_vizinho():
    assert cita_itens("conforme [NR-05, item 5.4.12.1 (p. 4)]", ["5.4.12"])
    assert cita_itens("item 5.4.6 da NR-05", ["5.4.6"])
    assert not cita_itens("item 5.4.60", ["5.4.6"])
    assert not cita_itens("item 15.4.6", ["5.4.6"])
    assert not cita_itens("item 5.3.1", ["3.1"])


def test_resumo_monta_tabela():
    execucao = {
        "data": "2026-12-03T10:00:00", "modelo": "m", "juiz": "j", "embeddings": "e",
        "resultados": [
            {"id": "c01", "categoria": "calculo",
             "agente": {"correta": True, "rota": "calculo", "ferramentas": [{"nome": "x"}], "latencia_s": 2.0},
             "baseline": {"correta": False, "justificativa": "errou o grau", "latencia_s": 1.0}},
            {"id": "n01", "categoria": "norma",
             "agente": {"correta": True, "rota": "norma", "cita_item": True, "latencia_s": 2.0},
             "baseline": {"correta": True, "cita_item": False, "latencia_s": 1.0}},
        ],
    }
    md = resumo(execucao)
    assert "| calculo | 1/1 (100%) | 0/1 (0%) |" in md
    assert "| cita o item correto (norma) | 1/1 (100%) | 0/1 (0%) |" in md
    assert "**c01 (baseline)**: errou o grau" in md
