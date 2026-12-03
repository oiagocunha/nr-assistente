"""Quadros de dimensionamento das NRs e os cálculos sobre eles (sem LLM).

Fontes (PDFs oficiais em data/raw, baixados de gov.br):
- NR-05, Quadro I - Dimensionamento da CIPA (NR05atualizada2023.pdf, página 11)
- NR-04, Anexo II - Dimensionamento do SESMT (nr-04-atualizada-2023.pdf, páginas 30-31)

A transcrição abaixo é conferida célula a célula contra o PDF em
tests/test_quadros_pdf.py, que lê a grade da tabela pelas bordas desenhadas.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

# --------------------------------------------------------------------------- CIPA
FAIXAS_CIPA: tuple[tuple[int, int], ...] = (
    (0, 19), (20, 29), (30, 50), (51, 80), (81, 100), (101, 120), (121, 140),
    (141, 300), (301, 500), (501, 1000), (1001, 2500), (2501, 5000), (5001, 10000),
)
CIPA_EFETIVOS: dict[int, tuple[int, ...]] = {
    1: (0, 0, 0, 0, 1, 1, 1, 1, 2, 4, 5, 6, 8),
    2: (0, 0, 0, 1, 1, 2, 2, 3, 4, 5, 6, 8, 10),
    3: (0, 1, 1, 2, 2, 2, 3, 4, 5, 6, 8, 10, 12),
    4: (0, 1, 2, 3, 3, 4, 4, 4, 5, 6, 9, 11, 13),
}
CIPA_SUPLENTES: dict[int, tuple[int, ...]] = {
    1: (0, 0, 0, 0, 1, 1, 1, 1, 2, 3, 4, 5, 6),
    2: (0, 0, 0, 1, 1, 1, 1, 2, 3, 4, 5, 6, 8),
    3: (0, 1, 1, 1, 1, 1, 2, 2, 4, 4, 6, 8, 8),
    4: (0, 1, 1, 2, 2, 2, 2, 3, 4, 5, 7, 8, 10),
}
# "Acima de 10.000 para cada grupo de 2500 acrescentar": (efetivos, suplentes)
CIPA_ACRESCIMO: dict[int, tuple[int, int]] = {1: (1, 1), 2: (1, 1), 3: (2, 2), 4: (2, 2)}

FONTE_CIPA = "NR-05, Quadro I - Dimensionamento da CIPA (PDF oficial, p. 11)"

# -------------------------------------------------------------------------- SESMT
FAIXAS_SESMT: tuple[tuple[int, int], ...] = (
    (50, 100), (101, 250), (251, 500), (501, 1000), (1001, 2000), (2001, 3500), (3501, 5000),
)
PROFISSIONAIS: dict[str, str] = {
    "tecnico_seguranca": "Técnico de Segurança do Trabalho",
    "engenheiro_seguranca": "Engenheiro de Segurança do Trabalho",
    "aux_tec_enfermagem": "Auxiliar/Técnico de Enfermagem do Trabalho",
    "enfermeiro": "Enfermeiro do Trabalho",
    "medico": "Médico do Trabalho",
}
# Células como impressas: "" vazio, "1" integral, "1*" tempo parcial,
# "1***" pode ser substituído por enfermeiro do trabalho em tempo parcial.
# Oito colunas: as sete faixas + "acima de 5.000, para cada grupo de 4.000 ou fração acima de 2.000".
SESMT: dict[int, dict[str, tuple[str, ...]]] = {
    1: {
        "tecnico_seguranca":    ("", "", "", "1", "1", "1", "2", "1"),
        "engenheiro_seguranca": ("", "", "", "", "", "1*", "1", "1*"),
        "aux_tec_enfermagem":   ("", "", "", "", "", "1***", "1", "1"),
        "enfermeiro":           ("", "", "", "", "", "", "1*", ""),
        "medico":               ("", "", "", "", "1*", "1*", "1", "1*"),
    },
    2: {
        "tecnico_seguranca":    ("", "", "", "1", "1", "2", "5", "1"),
        "engenheiro_seguranca": ("", "", "", "", "1*", "1", "1", "1*"),
        "aux_tec_enfermagem":   ("", "", "", "", "1***", "1***", "1", "1"),
        "enfermeiro":           ("", "", "", "", "", "", "1", ""),
        "medico":               ("", "", "", "", "1*", "1", "1", "1"),
    },
    3: {
        "tecnico_seguranca":    ("", "1", "2", "3", "4", "6", "8", "3"),
        "engenheiro_seguranca": ("", "", "", "1*", "1", "1", "2", "1"),
        "aux_tec_enfermagem":   ("", "", "", "", "1***", "1", "1", "1"),
        "enfermeiro":           ("", "", "", "", "", "1", "1", ""),
        "medico":               ("", "", "", "1*", "1", "1", "2", "1"),
    },
    4: {
        "tecnico_seguranca":    ("1", "2", "3", "4", "5", "8", "10", "3"),
        "engenheiro_seguranca": ("", "1*", "1*", "1", "1", "2", "3", "1"),
        "aux_tec_enfermagem":   ("", "", "", "1***", "1***", "1", "1", "1"),
        "enfermeiro":           ("", "", "", "", "", "1", "1", ""),
        "medico":               ("", "1*", "1*", "1", "1", "2", "3", "1"),
    },
}

FONTE_SESMT = "NR-04, Anexo II - Dimensionamento do SESMT (PDF oficial, p. 30-31)"


def _validar(grau_risco: int, quantidade: int, nome: str) -> None:
    if grau_risco not in (1, 2, 3, 4):
        raise ValueError("grau_risco deve ser 1, 2, 3 ou 4 (NR-04, Anexo I)")
    if quantidade < 0:
        raise ValueError(f"{nome} não pode ser negativo")


def _faixa(n: int, faixas: tuple[tuple[int, int], ...]) -> int | None:
    for i, (ini, fim) in enumerate(faixas):
        if ini <= n <= fim:
            return i
    return None


def _rotulo(ini: int, fim: int) -> str:
    return f"{ini:,} a {fim:,}".replace(",", ".")


# --------------------------------------------------------------------------- CIPA
@dataclass
class ResultadoCIPA:
    grau_risco: int
    numero_empregados: int
    faixa: str
    efetivos: int
    suplentes: int
    grupos_adicionais: int = 0
    observacoes: list[str] = field(default_factory=list)
    fonte: str = FONTE_CIPA

    def para_dict(self) -> dict:
        return asdict(self)


def dimensionar_cipa(grau_risco: int, numero_empregados: int) -> ResultadoCIPA:
    """Número de integrantes efetivos e suplentes da CIPA (NR-05, Quadro I)."""
    _validar(grau_risco, numero_empregados, "numero_empregados")
    obs: list[str] = []
    i = _faixa(numero_empregados, FAIXAS_CIPA)
    if i is not None:
        faixa = _rotulo(*FAIXAS_CIPA[i])
        efetivos, suplentes, grupos = CIPA_EFETIVOS[grau_risco][i], CIPA_SUPLENTES[grau_risco][i], 0
    else:
        # Interpretação adotada: só grupos completos de 2.500 (o quadro não fala em "fração",
        # ao contrário do Anexo II da NR-04).
        grupos = (numero_empregados - 10000) // 2500
        add_ef, add_sup = CIPA_ACRESCIMO[grau_risco]
        efetivos = CIPA_EFETIVOS[grau_risco][-1] + grupos * add_ef
        suplentes = CIPA_SUPLENTES[grau_risco][-1] + grupos * add_sup
        faixa = "acima de 10.000"
        obs.append(
            f"Acima de 10.000: valores da faixa 5.001 a 10.000 acrescidos de {grupos} grupo(s) "
            "completo(s) de 2.500 empregados. O Quadro I não menciona 'fração'; esta é a "
            "interpretação adotada e deve ser confirmada por profissional de SST."
        )
    if efetivos == 0:
        obs.append(
            "O estabelecimento não se enquadra no Quadro I. Se não for atendido por SESMT, a "
            "organização nomeia um representante entre seus empregados (item 5.4.13); se for "
            "atendido por SESMT, este desempenha as atribuições da CIPA (5.4.13.1). O MEI está "
            "dispensado de nomear o representante (5.4.13.2)."
        )
    obs.append(
        "A CIPA é constituída por estabelecimento (5.4.1). Regras setoriais (ex.: Anexo I da "
        "NR-05, indústria da construção) e regime sazonal (5.4.2) não alteram o quadro, mas "
        "mudam a base de cálculo; confira o texto da norma."
    )
    return ResultadoCIPA(grau_risco, numero_empregados, faixa, efetivos, suplentes, grupos, obs)


# -------------------------------------------------------------------------- SESMT
@dataclass
class Profissional:
    codigo: str
    nome: str
    tempo_integral: int = 0
    tempo_parcial: int = 0
    substituivel_por_enfermeiro_parcial: int = 0

    @property
    def total(self) -> int:
        return self.tempo_integral + self.tempo_parcial + self.substituivel_por_enfermeiro_parcial


def _somar_celula(p: Profissional, celula: str, vezes: int = 1) -> None:
    if not celula or vezes == 0:
        return
    qtd = int(celula.rstrip("*"))
    marca = celula[len(str(qtd)):]
    if marca == "":
        p.tempo_integral += qtd * vezes
    elif marca == "*":
        p.tempo_parcial += qtd * vezes
    elif marca == "***":
        p.substituivel_por_enfermeiro_parcial += qtd * vezes
    else:
        raise ValueError(f"Célula desconhecida: {celula!r}")


@dataclass
class ResultadoSESMT:
    grau_risco: int
    numero_trabalhadores: int
    faixa: str
    obrigatorio: bool
    profissionais: list[dict]
    grupos_adicionais: int = 0
    observacoes: list[str] = field(default_factory=list)
    fonte: str = FONTE_SESMT

    def para_dict(self) -> dict:
        return asdict(self)


def grupos_acima_de_5000(numero_trabalhadores: int) -> int:
    """Grupos de 4.000 ou fração acima de 2.000 que excedem 5.000 trabalhadores."""
    excedente = max(0, numero_trabalhadores - 5000)
    grupos, resto = divmod(excedente, 4000)
    return grupos + (1 if resto > 2000 else 0)


def dimensionar_sesmt(
    grau_risco: int, numero_trabalhadores: int, estabelecimento_de_saude: bool = False
) -> ResultadoSESMT:
    """Composição mínima do SESMT (NR-04, Anexo II)."""
    _validar(grau_risco, numero_trabalhadores, "numero_trabalhadores")
    tabela = SESMT[grau_risco]
    profs = {cod: Profissional(cod, nome) for cod, nome in PROFISSIONAIS.items()}
    obs: list[str] = []
    grupos = 0

    if numero_trabalhadores < 50:
        faixa = "abaixo de 50"
    elif numero_trabalhadores <= 5000:
        i = _faixa(numero_trabalhadores, FAIXAS_SESMT)
        faixa = _rotulo(*FAIXAS_SESMT[i])
        for cod, p in profs.items():
            _somar_celula(p, tabela[cod][i])
    else:
        grupos = grupos_acima_de_5000(numero_trabalhadores)
        faixa = "acima de 5.000"
        for cod, p in profs.items():
            _somar_celula(p, tabela[cod][6])
            _somar_celula(p, tabela[cod][7], grupos)
        obs.append(
            f"Acima de 5.000: dimensionamento da faixa 3.501 a 5.000 acrescido de {grupos} "
            "grupo(s) de 4.000 ou fração acima de 2.000 (nota ** do Anexo II)."
        )

    if estabelecimento_de_saude and numero_trabalhadores > 500:
        enf = profs["enfermeiro"]
        if enf.tempo_integral == 0:
            enf.tempo_integral = 1
            enf.tempo_parcial = max(0, enf.tempo_parcial - 1)
        obs.append(
            "Observação A do Anexo II: hospitais, ambulatórios, maternidades, casas de saúde e "
            "repouso, clínicas e similares com mais de 500 trabalhadores devem contratar um "
            "enfermeiro do trabalho em tempo integral."
        )

    lista = [
        {**asdict(p), "total": p.total} for p in profs.values() if p.total > 0
    ]
    obrigatorio = bool(lista)
    if not obrigatorio:
        obs.append(
            "Este número de trabalhadores não exige SESMT próprio pelo Anexo II para esse grau "
            "de risco. Verifique as modalidades regionalizado ou estadual (itens 4.4.3 e 4.4.4) "
            "e a CIPA ou representante da NR-05."
        )
    else:
        obs.append(
            "Tempo parcial (*): no mínimo 15 h semanais; tempo integral: 30 h semanais para "
            "engenheiro, médico e enfermeiro (item 4.3.7). Técnico de segurança e auxiliar/"
            "técnico de enfermagem: 44 h semanais (item 4.3.5)."
        )
        if any(p.substituivel_por_enfermeiro_parcial for p in profs.values()):
            obs.append(
                "(***) O empregador pode optar por um enfermeiro do trabalho em tempo parcial "
                "no lugar do auxiliar/técnico de enfermagem do trabalho."
            )
    obs.append(
        "O grau de risco a usar é o maior entre a atividade principal (CNPJ) e a "
        "preponderante, que ocupa mais trabalhadores (itens 4.5.1 a 4.5.1.2.1)."
    )
    return ResultadoSESMT(grau_risco, numero_trabalhadores, faixa, obrigatorio, lista, grupos, obs)
