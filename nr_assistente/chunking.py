"""Divide o texto das NRs em trechos por item normativo (ex.: 5.4.13), com página.

Dividir por item, e não por número fixo de caracteres, faz cada trecho
corresponder a uma unidade citável da norma ("NR-05, item 5.4.13, p. 4").
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

import pymupdf

RODAPE = "Este texto não substitui o publicado no DOU"
ANEXO = re.compile(r"^ANEXO\s+([IVX]+)\b")  # só maiúsculo: o sumário usa "Anexo I - ..."
SECAO_ANEXO = re.compile(r"^(\d{1,2})\.\s+([A-ZÀ-Ú].{0,80})$")
ITEM_ANEXO_LETRA = re.compile(r"^([A-Z]\.\d{1,2})\s+-\s+(.*)$")
GRUPO_ANEXO_LETRA = re.compile(r"^([A-Z])\s+-\s+(EPI .*)$")


@dataclass
class Trecho:
    nr: str           # "NR-05"
    item: str         # "5.4.13", "Anexo I 3.1", "Anexo I A.1", "Histórico"
    secao: str        # título da seção em que o item está
    pagina: int       # página do PDF onde o item começa (1-based)
    texto: str

    @property
    def id(self) -> str:
        return f"{self.nr}|{self.item}"

    @property
    def citacao(self) -> str:
        return f"{self.nr}, item {self.item} (p. {self.pagina})"

    def texto_para_indexar(self) -> str:
        return f"{self.nr} - {self.secao}\nItem {self.item}\n{self.texto}"

    def para_dict(self) -> dict:
        return {**asdict(self), "id": self.id, "citacao": self.citacao}


def _linhas(pdf: Path, paginas_excluidas: set[int]) -> list[tuple[int, str]]:
    doc = pymupdf.open(str(pdf))
    saida = []
    for numero, page in enumerate(doc, start=1):
        if numero in paginas_excluidas:
            continue
        for linha in page.get_text().splitlines():
            linha = " ".join(linha.split())
            if linha and not linha.startswith(RODAPE):
                saida.append((numero, linha))
    return saida


def fatiar(
    pdf: str | Path,
    nr: str,
    anexos_excluidos: set[str] = frozenset(),
    paginas_excluidas: set[int] = frozenset(),
) -> list[Trecho]:
    """Gera um trecho por item. `anexos_excluidos` pula anexos que são tabelas
    servidas por ferramentas (ex.: Anexos I e II da NR-04)."""
    num_nr = str(int(nr.split("-")[1]))
    item_corpo = re.compile(rf"^({num_nr}(?:\.\d{{1,2}})+)\s+([A-ZÀ-Ú(].*)$")
    item_anexo = re.compile(r"^(\d{1,2}(?:\.\d{1,2})+)\s+([A-ZÀ-Ú(].*)$")

    trechos: dict[str, Trecho] = {}
    historico: list[str] = []
    atual: Trecho | None = None
    anexo: str | None = None
    pulando = False
    secao = ""

    def fechar() -> None:
        nonlocal atual
        if atual is None:
            return
        atual.texto = atual.texto.strip()
        # Itens de 1 nível no corpo (ex.: "4.7 Disposições finais") são títulos de seção,
        # inclusive quando o sumário cola o título dos anexos na mesma linha.
        eh_titulo = anexo is None and atual.item.count(".") == 1
        if not eh_titulo:
            anterior = trechos.get(atual.id)
            # o sumário repete os itens de seção; fica a versão mais longa
            if anterior is None or len(atual.texto) > len(anterior.texto):
                trechos[atual.id] = atual
        atual = None

    for pagina, linha in _linhas(Path(pdf), set(paginas_excluidas)):
        m = ANEXO.match(linha)
        if m and len(linha) < 80:
            fechar()
            anexo = m.group(1)
            pulando = anexo in anexos_excluidos
            secao = f"Anexo {anexo} - {linha[m.end():].strip(' -')}".strip(" -")
            continue
        if pulando:
            continue

        if anexo is None:
            m = item_corpo.match(linha)
            if m:
                fechar()
                item, resto = m.group(1), m.group(2)
                if item.count(".") == 1:
                    secao = f"{item} {resto.split(' Anexo ')[0]}"
                atual = Trecho(nr, item, secao, pagina, resto)
                continue
            if atual is None:
                if "Portaria" in linha:
                    historico.append(linha)
                continue
        else:
            m = SECAO_ANEXO.match(linha) or GRUPO_ANEXO_LETRA.match(linha)
            if m:
                fechar()
                secao = f"Anexo {anexo} - {m.group(1)} {m.group(2)}"
                continue
            m = item_anexo.match(linha) or ITEM_ANEXO_LETRA.match(linha)
            if m:
                fechar()
                atual = Trecho(nr, f"Anexo {anexo} {m.group(1)}", secao, pagina, m.group(2))
                continue
            if atual is None:
                continue
        atual.texto += " " + linha
    fechar()

    saida = list(trechos.values())
    if historico:
        saida.insert(0, Trecho(nr, "Histórico", "Publicação e alterações", 1, "\n".join(historico)))
    return saida


# Configuração das NRs indexadas
NRS = {
    "NR-04": {"arquivo": "nr-04.pdf", "anexos_excluidos": {"I", "II"}},
    "NR-05": {"arquivo": "nr-05.pdf", "paginas_excluidas": {11}},  # p. 11 = Quadro I
    "NR-06": {"arquivo": "nr-06.pdf"},
}


def fatiar_todas(pasta: Path) -> list[Trecho]:
    trechos: list[Trecho] = []
    for nr, cfg in NRS.items():
        trechos += fatiar(
            pasta / cfg["arquivo"], nr,
            anexos_excluidos=cfg.get("anexos_excluidos", set()),
            paginas_excluidas=cfg.get("paginas_excluidas", set()),
        )
    return trechos
