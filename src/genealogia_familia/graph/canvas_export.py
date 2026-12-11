"""Gerador de arquivo JSON Canvas 1.0 a partir do grafo genealogico em YAML."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from genealogia_familia.graph.loader import FamilyGraph, PersonRecord
from genealogia_familia.models import atomic_write_text

_NODE_W = 280
_NODE_H = 180
_GAP_SPOUSE = 40
_GAP_X = 90
_GAP_Y = 320


def _stable_id(prefix: str, key: str) -> str:
    return hashlib.sha1(f"{prefix}:{key}".encode()).hexdigest()[:16]


def _is_connected(p: PersonRecord, persons: dict[str, PersonRecord]) -> bool:
    if p.father_stem and p.father_stem in persons:
        return True
    if p.mother_stem and p.mother_stem in persons:
        return True
    if any(sp in persons for sp in p.spouse_stems):
        return True
    return any(ch in persons for ch in p.children_stems)


def _compute_generations(connected: dict[str, PersonRecord]) -> dict[str, int]:
    gen: dict[str, int] = {stem: 0 for stem in connected}
    n = len(connected)
    for _ in range(max(1, n * 2)):
        changed = False
        for stem, p in connected.items():
            for parent_stem in (p.father_stem, p.mother_stem):
                if parent_stem in connected:
                    target = gen[parent_stem] + 1
                    if target > gen[stem]:
                        gen[stem] = target
                        changed = True
            for sp_stem in p.spouse_stems:
                if sp_stem in connected:
                    mx = max(gen[stem], gen[sp_stem])
                    if gen[stem] != mx:
                        gen[stem] = mx
                        changed = True
                    if gen[sp_stem] != mx:
                        gen[sp_stem] = mx
                        changed = True
        if not changed:
            break

    if not gen:
        return gen
    min_g = min(gen.values())
    return {k: v - min_g for k, v in gen.items()}


def _node_color(confianca: str) -> str:
    return {
        "comprovado": "4",  # verde
        "provavel": "3",    # amarelo
        "hipotese": "2",    # laranja
    }.get(confianca.lower(), "1")


def _order_generation_row(
    stems: list[str],
    connected: dict[str, PersonRecord],
) -> list[list[str]]:
    """Agrupa conjuges na mesma unidade horizontal mantendo ordem deterministica."""
    remaining = set(stems)
    clusters: list[list[str]] = []
    for stem in sorted(stems, key=lambda s: connected[s].nome_completo.lower()):
        if stem not in remaining:
            continue
        cluster = [stem]
        remaining.remove(stem)
        for sp in connected[stem].spouse_stems:
            if sp in remaining:
                cluster.append(sp)
                remaining.remove(sp)
        clusters.append(cluster)
    return clusters


def build_canvas_data(graph: FamilyGraph) -> dict[str, Any]:
    """Constroi estrutura JSON Canvas 1.0 sem sobreposicao para o grafo familiar."""
    persons = graph.persons_by_stem
    connected = {s: p for s, p in persons.items() if _is_connected(p, persons)}
    disconnected = sorted(
        (p for s, p in persons.items() if s not in connected),
        key=lambda item: item.nome_completo.lower(),
    )

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    node_ids: dict[str, str] = {}

    max_tree_x = 0

    if connected:
        gens = _compute_generations(connected)
        by_gen: dict[int, list[str]] = defaultdict(list)
        for stem, g in gens.items():
            by_gen[g].append(stem)

        row_widths: dict[int, int] = {}
        row_clusters: dict[int, list[list[str]]] = {}
        for g, stems in sorted(by_gen.items()):
            clusters = _order_generation_row(stems, connected)
            row_clusters[g] = clusters
            width = 0
            for idx, cl in enumerate(clusters):
                if idx > 0:
                    width += _GAP_X
                width += len(cl) * _NODE_W + max(0, len(cl) - 1) * _GAP_SPOUSE
            row_widths[g] = width

        max_row_w = max(row_widths.values(), default=0)

        for g, clusters in sorted(row_clusters.items()):
            y = g * _GAP_Y
            x = (max_row_w - row_widths[g]) // 2
            for cl_idx, cluster in enumerate(clusters):
                if cl_idx > 0:
                    x += _GAP_X
                for m_idx, stem in enumerate(cluster):
                    if m_idx > 0:
                        x += _GAP_SPOUSE
                    p = connected[stem]
                    nid = _stable_id("node", p.stem)
                    node_ids[p.stem] = nid
                    nodes.append(
                        {
                            "id": nid,
                            "type": "file",
                            "file": p.rel_path,
                            "x": x,
                            "y": y,
                            "width": _NODE_W,
                            "height": _NODE_H,
                            "color": _node_color(p.confianca),
                        }
                    )
                    x += _NODE_W
                    max_tree_x = max(max_tree_x, x)

        # Arestas de conjuges (sem duplicacao)
        seen_spouses: set[tuple[str, str]] = set()
        for stem, p in sorted(connected.items()):
            for sp in p.spouse_stems:
                if sp not in connected:
                    continue
                pair = (min(stem, sp), max(stem, sp))
                if pair in seen_spouses:
                    continue
                seen_spouses.add(pair)
                left_node, right_node = pair
                # Verifica qual esta mais a esquerda para escolher lado limpo
                left_x = next(n["x"] for n in nodes if n["id"] == node_ids[left_node])
                right_x = next(n["x"] for n in nodes if n["id"] == node_ids[right_node])
                if left_x > right_x:
                    left_node, right_node = right_node, left_node
                edges.append(
                    {
                        "id": _stable_id("spouse", f"{pair[0]}:{pair[1]}"),
                        "fromNode": node_ids[left_node],
                        "fromSide": "right",
                        "toNode": node_ids[right_node],
                        "toSide": "left",
                        "label": "conjuge",
                    }
                )

        # Arestas pai/mae -> filho
        for stem, p in sorted(connected.items()):
            for rel_label, parent_stem in (("pai", p.father_stem), ("mae", p.mother_stem)):
                if parent_stem not in connected:
                    continue
                edges.append(
                    {
                        "id": _stable_id("parent", f"{parent_stem}->{stem}:{rel_label}"),
                        "fromNode": node_ids[parent_stem],
                        "fromSide": "bottom",
                        "toNode": node_ids[stem],
                        "toSide": "top",
                        "label": rel_label,
                    }
                )

    if disconnected:
        cols = 2
        pad_x = 40
        pad_top = 70
        pad_bottom = 40
        gap_cell = 40
        grp_x = (max_tree_x + 180) if connected else 0
        grp_y = 0

        rows = (len(disconnected) + cols - 1) // cols
        actual_cols = min(cols, len(disconnected))
        grp_w = pad_x * 2 + actual_cols * _NODE_W + max(0, actual_cols - 1) * gap_cell
        grp_h = pad_top + pad_bottom + rows * _NODE_H + max(0, rows - 1) * gap_cell

        nodes.append(
            {
                "id": _stable_id("group", "parentesco-a-confirmar"),
                "type": "group",
                "label": "Familiares citados (parentesco a confirmar)",
                "x": grp_x,
                "y": grp_y,
                "width": grp_w,
                "height": grp_h,
            }
        )

        for idx, p in enumerate(disconnected):
            r, c = divmod(idx, cols)
            nx = grp_x + pad_x + c * (_NODE_W + gap_cell)
            ny = grp_y + pad_top + r * (_NODE_H + gap_cell)
            nid = _stable_id("node", p.stem)
            node_ids[p.stem] = nid
            nodes.append(
                {
                    "id": nid,
                    "type": "file",
                    "file": p.rel_path,
                    "x": nx,
                    "y": ny,
                    "width": _NODE_W,
                    "height": _NODE_H,
                    "color": _node_color(p.confianca),
                }
            )

    return {"nodes": nodes, "edges": edges}


def export_canvas(
    graph: FamilyGraph,
    output_path: Path,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Gera e grava o arquivo JSON Canvas 1.0 no destino informado."""
    data = build_canvas_data(graph)
    if not dry_run:
        serialized = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        atomic_write_text(output_path, serialized)
    return data
