"""Leitura de tabelas dos PDFs oficiais a partir das linhas desenhadas na página.

O texto "corrido" extraído do PDF embaralha as colunas dos quadros (células vazias
somem). Aqui as bordas da tabela (linhas e retângulos finos) definem a grade, e cada
palavra é colocada na célula que contém o seu centro.
"""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf

CODIGO_CNAE = re.compile(r"\d{2}\.\d{2}-\d")


def _agrupar(valores: set[float], tolerancia: float = 2.0) -> list[float]:
    saida: list[float] = []
    for v in sorted(valores):
        if not saida or v - saida[-1] > tolerancia:
            saida.append(v)
    return saida


def linhas_da_grade(page: pymupdf.Page) -> tuple[list[float], list[float]]:
    """Coordenadas y das linhas horizontais e x das verticais desenhadas na página."""
    hs: set[float] = set()
    vs: set[float] = set()
    for desenho in page.get_drawings():
        for item in desenho["items"]:
            if item[0] == "l":
                a, b = item[1], item[2]
                if abs(a.y - b.y) < 0.5 and abs(a.x - b.x) > 5:
                    hs.add(round(a.y, 1))
                if abs(a.x - b.x) < 0.5 and abs(a.y - b.y) > 5:
                    vs.add(round(a.x, 1))
            elif item[0] == "re":
                r = item[1]
                if r.height < 1.5 and r.width > 5:
                    hs.add(round((r.y0 + r.y1) / 2, 1))
                if r.width < 1.5 and r.height > 5:
                    vs.add(round((r.x0 + r.x1) / 2, 1))
    return _agrupar(hs), _agrupar(vs)


def grade(page: pymupdf.Page) -> list[list[str]]:
    """Matriz de textos das células da tabela desenhada na página."""
    hs, vs = linhas_da_grade(page)
    palavras = page.get_text("words")
    linhas = []
    for topo, base in zip(hs, hs[1:]):
        if base - topo < 3:
            continue
        linha = []
        for esq, dir_ in zip(vs, vs[1:]):
            dentro = [
                w for w in palavras
                if topo <= (w[1] + w[3]) / 2 < base and esq <= (w[0] + w[2]) / 2 < dir_
            ]
            dentro.sort(key=lambda w: (round(w[1]), w[0]))
            linha.append(" ".join(w[4] for w in dentro))
        linhas.append(linha)
    return linhas


def extrair_cnae(pdf: str | Path) -> list[tuple[str, str, int, int]]:
    """Anexo I da NR-04: (código CNAE da classe, denominação, grau de risco, página).

    As linhas da tabela vêm das bordas horizontais; as colunas, da posição x
    (código à esquerda, grau na margem direita). Não uso as bordas verticais porque
    a página 30 mistura o fim desta tabela com o início do Anexo II.

    Particularidades do PDF tratadas aqui:
    - o grau às vezes vem "colado" à última palavra da denominação (ex.: "artigos3");
    - linhas de grupo (ex.: "87.3") podem trazer um grau impresso; são ignoradas,
      pois só as classes (formato NN.NN-N) entram na tabela.
    """
    doc = pymupdf.open(str(pdf))
    registros: list[tuple[str, str, int, int]] = []
    for numero, page in enumerate(doc, start=1):
        largura = page.rect.width
        palavras = page.get_text("words")
        if not any(CODIGO_CNAE.fullmatch(w[4]) for w in palavras):
            continue
        hs, _ = linhas_da_grade(page)
        for topo, base in zip(hs, hs[1:]):
            linha = sorted(
                (w for w in palavras if topo <= (w[1] + w[3]) / 2 < base),
                key=lambda w: (round(w[1]), w[0]),
            )
            codigos = [w for w in linha if CODIGO_CNAE.fullmatch(w[4]) and w[0] < 0.2 * largura]
            if not codigos:
                continue
            if len(codigos) > 1:
                raise ValueError(f"Mais de um código na mesma linha (página {numero})")
            graus = [w for w in linha if w[0] > 0.8 * largura and w[4] in {"1", "2", "3", "4"}]
            texto = [w[4] for w in linha if w is not codigos[0] and not any(w is g for g in graus)]
            if not graus and texto:
                colado = re.fullmatch(r"(.*\D)([1-4])", texto[-1])
                if colado:
                    texto[-1], graus = colado.group(1), [(0, 0, 0, 0, colado.group(2))]
            if len(graus) != 1:
                raise ValueError(f"Grau de risco ilegível para {codigos[0][4]} na página {numero}")
            registros.append((codigos[0][4], " ".join(texto), int(graus[0][4]), numero))
    codigos = [r[0] for r in registros]
    if len(codigos) != len(set(codigos)):
        raise ValueError("Código CNAE duplicado na extração")
    return registros
