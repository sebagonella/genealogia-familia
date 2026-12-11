"""Analise de lacunas genealogicas e sugestao de acervos compativeis."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from genealogia_familia.config import normalizar_texto
from genealogia_familia.graph.loader import FamilyGraph, PersonRecord


@dataclass
class PersonGap:
    """Resumo de lacunas e sugestoes de pesquisa para uma pessoa."""

    stem: str
    nome_completo: str
    confianca: str
    status: str
    score_prioridade: int
    lacunas: list[str] = field(default_factory=list)
    acervos_sugeridos: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Converte para dicionario serializavel."""
        return asdict(self)


def _sugerir_acervos(p: PersonRecord, lacunas: list[str]) -> list[str]:
    sugestoes: list[str] = []
    locais = normalizar_texto(f"{p.born_place} {p.died_place} {p.ramo}")

    locais_alvo = ("rio", "rj", "niteroi", "brasil")
    if ("sem_obito" in lacunas or "confianca_nao_comprovada" in lacunas) and (
        not locais or any(loc in locais for loc in locais_alvo)
    ):
        sugestoes.append("Hemeroteca Digital BN (notas de falecimento/missa)")
        sugestoes.append("FamilySearch / Santa Casa (livros de sepultamento)")
        sugestoes.append("SIAN / Cartorios Estaduais RJ-Niteroi (registro civil)")

    if "sem_nascimento" in lacunas or "sem_pais" in lacunas:
        if "ital" in locais:
            sugestoes.append("Portale Antenati / FamilySearch Italia (nascimentos e matrimonios)")
            sugestoes.append("Arquivo Nacional / Hospedaria de Imigrantes (listas de bordo)")
        elif "portug" in locais:
            sugestoes.append(
                "Tombo.pt / Arquivos Distritais de Portugal (paroquiais e passaportes)"
            )
        else:
            sugestoes.append("FamilySearch Registros Civis e Paroquiais do Brasil")

    if "sem_id_externo" in lacunas:
        sugestoes.append("MyHeritage & FamilySearch (confrontar perfis existentes)")

    # Remove duplicatas preservando ordem
    unicos: list[str] = []
    for s in sugestoes:
        if s not in unicos:
            unicos.append(s)
    return unicos


def analyze_gaps(graph: FamilyGraph) -> list[PersonGap]:
    """Identifica lacunas por pessoa e ordena por prioridade de investigacao."""
    gaps: list[PersonGap] = []
    for p in graph.persons_by_stem.values():
        lacunas: list[str] = []
        score = 0

        if not p.born and p.born_precision == "desconhecida":
            lacunas.append("sem_nascimento")
            score += 2
        if not p.vivo and not p.died and p.died_precision == "desconhecida":
            lacunas.append("sem_obito")
            score += 2
        if not p.father_stem and not p.mother_stem:
            lacunas.append("sem_pais")
            score += 3
        if p.confianca != "comprovado":
            lacunas.append("confianca_nao_comprovada")
            score += 2
        if not p.fontes_stems:
            lacunas.append("sem_fontes")
            score += 3
        if not p.familysearch_id and not p.myheritage_id:
            lacunas.append("sem_id_externo")
            score += 1

        if lacunas:
            gaps.append(
                PersonGap(
                    stem=p.stem,
                    nome_completo=p.nome_completo,
                    confianca=p.confianca,
                    status=p.status,
                    score_prioridade=score,
                    lacunas=lacunas,
                    acervos_sugeridos=_sugerir_acervos(p, lacunas),
                )
            )

    gaps.sort(key=lambda g: (-g.score_prioridade, g.nome_completo.lower()))
    return gaps
