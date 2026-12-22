"""Baseline robusto, degradação, disponibilidade/SLO e ranking.

Regras honestas:
- "bloqueado" e "desconhecido" saem do denominador da disponibilidade
  (não são queda nem sucesso) e são reportados à parte;
- degradação por latência compara o serviço com o próprio histórico
  (mediana + MAD), não com um número universal;
- sem histórico mínimo, não há veredito de anomalia.
"""
from __future__ import annotations

import statistics
from collections import defaultdict

MIN_AMOSTRAS_BASELINE = 8
# z robusto (MAD) acima disto = latência fora do padrão do próprio serviço
Z_DEGRADACAO = 3.5
SLO_ALVO = 0.99  # 99% de disponibilidade mensal


def baseline(latencias: list[float]) -> dict | None:
    """Mediana e MAD das latências históricas (só medições com resposta)."""
    valores = [v for v in latencias if v is not None]
    if len(valores) < MIN_AMOSTRAS_BASELINE:
        return None
    mediana = statistics.median(valores)
    mad = statistics.median([abs(v - mediana) for v in valores])
    return {"mediana_ms": round(mediana, 1), "mad_ms": round(mad, 1),
            "amostras": len(valores)}


def z_robusto(valor: float, base: dict) -> float:
    mad = base["mad_ms"]
    if mad == 0:
        return 0.0 if valor <= base["mediana_ms"] else float("inf")
    return 0.6745 * (valor - base["mediana_ms"]) / mad


def avaliar_degradacao(latencia_atual: float | None,
                       historico: list[float]) -> dict:
    base = baseline(historico)
    if base is None or latencia_atual is None:
        return {"degradado": False, "motivo": "histórico insuficiente",
                "baseline": base}
    z = z_robusto(latencia_atual, base)
    degradado = z > Z_DEGRADACAO
    return {
        "degradado": degradado,
        "motivo": (f"latência {latencia_atual:.0f} ms vs mediana "
                   f"{base['mediana_ms']:.0f} ms (z robusto {z:.1f})"
                   if degradado else "dentro do padrão do serviço"),
        "baseline": base,
    }


def disponibilidade(medicoes: list[dict]) -> dict:
    """Disponibilidade, SLO e error budget de um conjunto de medições."""
    validas = [m for m in medicoes
               if m["status"] in ("operacional", "degradado", "fora_do_ar")]
    inconclusivas = len(medicoes) - len(validas)
    if not validas:
        return {"disponibilidade": None, "amostras_validas": 0,
                "inconclusivas": inconclusivas, "error_budget_restante": None}
    no_ar = sum(1 for m in validas if m["status"] != "fora_do_ar")
    disp = no_ar / len(validas)
    # Fração do orçamento de erro (1 - SLO) ainda não consumida.
    consumido = (1 - disp) / (1 - SLO_ALVO) if SLO_ALVO < 1 else 0.0
    return {
        "disponibilidade": round(disp, 4),
        "amostras_validas": len(validas),
        "inconclusivas": inconclusivas,
        "error_budget_restante": round(max(0.0, 1 - consumido), 4),
        "slo_alvo": SLO_ALVO,
        "dentro_do_slo": disp >= SLO_ALVO,
    }


def ranking(medicoes: list[dict], nomes: dict[str, str]) -> list[dict]:
    """Ranking de confiabilidade: disponibilidade, depois latência p50."""
    por_servico: dict[str, list[dict]] = defaultdict(list)
    for m in medicoes:
        por_servico[m["servico_id"]].append(m)
    linhas = []
    for sid, ms in por_servico.items():
        disp = disponibilidade(ms)
        lat = [m["latencia_ms"] for m in ms if m.get("latencia_ms") is not None]
        linhas.append({
            "servico_id": sid,
            "nome": nomes.get(sid, sid),
            **disp,
            "latencia_mediana_ms": (round(statistics.median(lat), 1)
                                    if lat else None),
            "total_medicoes": len(ms),
        })
    linhas.sort(key=lambda l: (
        l["disponibilidade"] is None,
        -(l["disponibilidade"] or 0),
        l["latencia_mediana_ms"] if l["latencia_mediana_ms"] is not None
        else float("inf"),
    ))
    return linhas


def correlacao_simultanea(medicoes: list[dict],
                          categorias: dict[str, str]) -> list[dict]:
    """Grupos de serviços degradados/fora na mesma coleta.

    Evidência fraca e rotulada como tal: simultaneidade sugere causa
    comum (categoria/infraestrutura), não prova. Sem afirmar provedor.
    """
    por_coleta: dict[str, list[dict]] = defaultdict(list)
    for m in medicoes:
        if m["status"] in ("degradado", "fora_do_ar"):
            por_coleta[m["coletado_em"]].append(m)
    grupos = []
    for quando, ms in sorted(por_coleta.items()):
        if len(ms) < 3:
            continue
        cats: dict[str, int] = defaultdict(int)
        for m in ms:
            cats[categorias.get(m["servico_id"], "?")] += 1
        grupos.append({
            "coletado_em": quando,
            "servicos_afetados": sorted(m["servico_id"] for m in ms),
            "por_categoria": dict(cats),
            "leitura": ("degradação simultânea em vários serviços; "
                        "causa comum é hipótese, não conclusão"),
        })
    return grupos
