"""Incidentes a partir da série de medições.

Um incidente abre após FALHAS_PARA_ABRIR medições consecutivas
"fora_do_ar" do mesmo serviço (uma falha isolada pode ser ruído da
própria coleta) e fecha na primeira medição "operacional"/"degradado".
"Bloqueado"/"desconhecido" não abrem nem fecham incidente.
"""
from __future__ import annotations

from collections import defaultdict

FALHAS_PARA_ABRIR = 2


def detectar_incidentes(medicoes: list[dict]) -> list[dict]:
    por_servico: dict[str, list[dict]] = defaultdict(list)
    for m in medicoes:
        por_servico[m["servico_id"]].append(m)
    incidentes: list[dict] = []
    for sid, ms in por_servico.items():
        ms = sorted(ms, key=lambda m: m["coletado_em"])
        falhas_seguidas = 0
        aberto: dict | None = None
        for m in ms:
            if m["status"] == "fora_do_ar":
                falhas_seguidas += 1
                if aberto is None and falhas_seguidas >= FALHAS_PARA_ABRIR:
                    aberto = {
                        "servico_id": sid,
                        "inicio": m["coletado_em"],
                        "fim": None,
                        "status": "aberto",
                        "motivo": m.get("motivo", ""),
                        "medicoes_fora": falhas_seguidas,
                    }
                elif aberto is not None:
                    aberto["medicoes_fora"] += 1
            elif m["status"] in ("operacional", "degradado"):
                falhas_seguidas = 0
                if aberto is not None:
                    aberto["fim"] = m["coletado_em"]
                    aberto["status"] = "resolvido"
                    incidentes.append(aberto)
                    aberto = None
            # bloqueado/desconhecido: ignora, sem concluir nada
        if aberto is not None:
            incidentes.append(aberto)
    return sorted(incidentes, key=lambda i: i["inicio"], reverse=True)
