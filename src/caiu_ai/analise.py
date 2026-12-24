"""Baseline robusto, degradação, disponibilidade/SLO e ranking.

Regras honestas:
- "bloqueado" e "desconhecido" saem do denominador da disponibilidade
  (não são queda nem sucesso) e são reportados à parte;
- o baseline de latência é diagnóstico contra o próprio histórico e
  não muda sozinho o status gravado da medição;
- sem histórico mínimo, não há veredito de anomalia;
- disponibilidade/SLO atuais são por contagem de amostras conclusivas,
  não uma janela mensal ponderada pelo tempo.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import datetime, timezone

MIN_AMOSTRAS_BASELINE = 8
# z robusto (MAD) acima disto = latência fora do padrão do próprio serviço
Z_DEGRADACAO = 3.5
# Pisos para MAD/delta evitam que variação de fração de milissegundo em
# série muito estável vire "degradação" com z infinito.
MAD_MIN_MS = 10.0
DELTA_MIN_MS = 100.0
DELTA_MIN_RELATIVO = 0.5
SLO_ALVO = 0.99  # alvo de 99% sobre amostras conclusivas (ver docstring)
# Histórico antigo não tem coleta_id; medições afetadas a até 60 s do
# início do grupo são tratadas como o mesmo lote para correlação.
JANELA_CORRELACAO_LEGADO_S = 60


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
    mad = max(float(base["mad_ms"]), MAD_MIN_MS)
    return 0.6745 * (valor - base["mediana_ms"]) / mad


def avaliar_degradacao(latencia_atual: float | None,
                       historico: list[float]) -> dict:
    """Diagnóstico de baseline; não reclassifica a medição gravada."""
    base = baseline(historico)
    if base is None or latencia_atual is None:
        return {"degradado": False, "motivo": "histórico insuficiente",
                "baseline": base}
    z = z_robusto(latencia_atual, base)
    delta = latencia_atual - base["mediana_ms"]
    delta_minimo = max(DELTA_MIN_MS,
                       base["mediana_ms"] * DELTA_MIN_RELATIVO)
    degradado = z > Z_DEGRADACAO and delta >= delta_minimo
    return {
        "degradado": degradado,
        "motivo": (f"baseline: latência {latencia_atual:.0f} ms vs mediana "
                   f"{base['mediana_ms']:.0f} ms (z robusto {z:.1f})"
                   if degradado else "dentro do padrão do serviço"),
        "baseline": base,
    }


def disponibilidade(medicoes: list[dict]) -> dict:
    """Disponibilidade por amostras conclusivas e orçamento de erro.

    Ainda não é uma janela mensal ponderada pelo tempo nem desconta
    intervalos sem coleta; a interface/documentação devem dizer isso.
    """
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
        # Latência de bloqueio não representa desempenho do serviço.
        lat = [m["latencia_ms"] for m in ms
               if m["status"] in ("operacional", "degradado")
               and m.get("latencia_ms") is not None]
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
        l["nome"].lower(),
    ))
    return linhas


def _momento(medicao: dict) -> datetime:
    quando = datetime.fromisoformat(medicao["coletado_em"])
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return quando


def _grupos_correlacao(medicoes: list[dict]) -> list[tuple[str | None, list[dict]]]:
    """Agrupa afetados por coleta_id; legado usa janela temporal curta."""
    afetadas = [m for m in medicoes
                if m["status"] in ("degradado", "fora_do_ar")]
    afetadas.sort(key=lambda m: (_momento(m), m["servico_id"]))

    grupos: list[tuple[str | None, list[dict]]] = []
    por_id: dict[str, list[dict]] = {}
    legado_atual: list[dict] = []
    inicio_legado: datetime | None = None

    def fechar_legado() -> None:
        nonlocal legado_atual, inicio_legado
        if legado_atual:
            grupos.append((None, legado_atual))
        legado_atual = []
        inicio_legado = None

    for medicao in afetadas:
        coleta_id = medicao.get("coleta_id")
        if coleta_id:
            fechar_legado()
            if coleta_id not in por_id:
                por_id[coleta_id] = []
                grupos.append((coleta_id, por_id[coleta_id]))
            por_id[coleta_id].append(medicao)
            continue

        quando = _momento(medicao)
        if (inicio_legado is None
                or (quando - inicio_legado).total_seconds()
                > JANELA_CORRELACAO_LEGADO_S):
            fechar_legado()
            inicio_legado = quando
        legado_atual.append(medicao)
    fechar_legado()
    grupos.sort(key=lambda grupo: min(_momento(m) for m in grupo[1]))
    return grupos


def correlacao_simultanea(medicoes: list[dict],
                          categorias: dict[str, str]) -> list[dict]:
    """Grupos de serviços degradados/fora na mesma coleta.

    Evidência fraca e rotulada como tal: simultaneidade sugere causa
    comum (categoria/infraestrutura), não prova. Sem afirmar provedor.
    """
    grupos = []
    for coleta_id, ms in _grupos_correlacao(medicoes):
        # Um serviço repetido no mesmo lote conta uma única vez.
        por_servico: dict[str, dict] = {}
        for medicao in sorted(ms, key=_momento):
            por_servico.setdefault(medicao["servico_id"], medicao)
        afetados = list(por_servico.values())
        if len(afetados) < 3:
            continue
        cats: dict[str, int] = defaultdict(int)
        for medicao in afetados:
            cats[categorias.get(medicao["servico_id"], "?")] += 1
        grupo = {
            "coletado_em": min(m["coletado_em"] for m in afetados),
            "servicos_afetados": sorted(m["servico_id"] for m in afetados),
            "por_categoria": dict(cats),
            "leitura": ("degradação simultânea em vários serviços; "
                        "causa comum é hipótese, não conclusão"),
        }
        if coleta_id:
            grupo["coleta_id"] = coleta_id
        grupos.append(grupo)
    return grupos
