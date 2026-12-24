"""Baseline robusto, degradação, disponibilidade/SLO e ranking.

Regras honestas:
- "bloqueado" e "desconhecido" saem do denominador da disponibilidade
  (não são queda nem sucesso) e são reportados à parte;
- o baseline de latência é diagnóstico contra o próprio histórico e
  não muda sozinho o status gravado da medição;
- sem histórico mínimo, não há veredito de anomalia;
- a métrica principal de disponibilidade/SLO é temporal, em janela
  deslizante, ponderada apenas pelo tempo efetivamente observado;
  gaps e medições inconclusivas viram tempo não observado, com
  cobertura explícita. A contagem por amostras continua disponível
  como leitura secundária e rotulada.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone

MIN_AMOSTRAS_BASELINE = 8
# z robusto (MAD) acima disto = latência fora do padrão do próprio serviço
Z_DEGRADACAO = 3.5
# Pisos para MAD/delta evitam que variação de fração de milissegundo em
# série muito estável vire "degradação" com z infinito.
MAD_MIN_MS = 10.0
DELTA_MIN_MS = 100.0
DELTA_MIN_RELATIVO = 0.5
SLO_ALVO = 0.99  # alvo de 99% do tempo observado (ver docstring)
JANELA_SLO_DIAS = 30
# Uma medição conclusiva representa o estado por no máximo este tempo.
# A cadência nominal é 30 min; 45 min tolera atraso normal do cron sem
# transformar um gap longo em observação inventada.
TETO_COBERTURA_AMOSTRA_MIN = 45
# Abaixo disto, o número temporal é leitura provisória, não veredito.
COBERTURA_MINIMA_SLO = 0.80
STATUS_CONCLUSIVOS = ("operacional", "degradado", "fora_do_ar")
STATUS_NO_AR = ("operacional", "degradado")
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
    """Disponibilidade secundária por amostras conclusivas.

    Mantida para leitura complementar e compatibilidade. A métrica
    principal da interface é :func:`disponibilidade_temporal`.
    """
    validas = [m for m in medicoes
               if m.get("status") in STATUS_CONCLUSIVOS]
    inconclusivas = len(medicoes) - len(validas)
    if not validas:
        return {"disponibilidade": None, "amostras_validas": 0,
                "inconclusivas": inconclusivas, "error_budget_restante": None,
                "slo_alvo": SLO_ALVO, "dentro_do_slo": None,
                "tipo": "amostras_conclusivas"}
    no_ar = sum(1 for m in validas if m["status"] in STATUS_NO_AR)
    disp = no_ar / len(validas)
    consumido = (1 - disp) / (1 - SLO_ALVO) if SLO_ALVO < 1 else 0.0
    return {
        "disponibilidade": round(disp, 6),
        "amostras_validas": len(validas),
        "inconclusivas": inconclusivas,
        "error_budget_restante": round(max(0.0, 1 - consumido), 6),
        "slo_alvo": SLO_ALVO,
        "dentro_do_slo": disp >= SLO_ALVO,
        "tipo": "amostras_conclusivas",
    }


def _momento_seguro(medicao: dict) -> datetime | None:
    try:
        return _momento(medicao)
    except (KeyError, TypeError, ValueError):
        return None


def disponibilidade_temporal(
        medicoes: list[dict], *, agora: datetime | None = None,
        janela_dias: float = JANELA_SLO_DIAS,
        teto_cobertura_min: float = TETO_COBERTURA_AMOSTRA_MIN,
        slo_alvo: float = SLO_ALVO,
        cobertura_minima: float = COBERTURA_MINIMA_SLO) -> dict:
    """Disponibilidade ponderada pelo tempo observado numa janela móvel.

    Semântica:
    - a janela termina em ``agora``; sem ``agora``, termina na medição
      mais recente recebida, para o histórico não parecer observação
      atual quando a coleta parou;
    - uma medição conclusiva cobre do seu instante até a próxima
      medição do serviço (conclusiva ou não), limitada a
      ``teto_cobertura_min`` e às bordas da janela;
    - operacional/degradado é tempo no ar; fora_do_ar é tempo fora;
    - bloqueado/desconhecido não é up nem down: encerra a cobertura
      conclusiva anterior e o seu intervalo é inconclusivo/não
      observado;
    - antes da primeira medição, depois do teto e em gaps, o tempo é
      não observado. Ele não entra no denominador da disponibilidade,
      mas reduz ``cobertura`` e pode tornar a leitura provisória;
    - error budget é calculado sobre o tempo observado. Com cobertura
      abaixo de ``cobertura_minima``, ``dentro_do_slo`` é ``None``:
      há um número observado, mas não um veredito de SLO.
    """
    if janela_dias <= 0:
        raise ValueError("janela_dias deve ser positivo")
    if teto_cobertura_min <= 0:
        raise ValueError("teto_cobertura_min deve ser positivo")
    if not 0 < slo_alvo < 1:
        raise ValueError("slo_alvo deve estar entre 0 e 1")

    ordenadas: list[tuple[datetime, dict]] = []
    for medicao in medicoes:
        momento = _momento_seguro(medicao)
        if momento is not None:
            ordenadas.append((momento, medicao))
    ordenadas.sort(key=lambda item: item[0])

    if agora is None:
        fim = ordenadas[-1][0] if ordenadas else datetime.now(timezone.utc)
    else:
        fim = agora
        if fim.tzinfo is None:
            fim = fim.replace(tzinfo=timezone.utc)
    janela = timedelta(days=janela_dias)
    inicio = fim - janela
    teto = timedelta(minutes=teto_cobertura_min)

    tempo_no_ar = 0.0
    tempo_fora = 0.0
    tempo_inconclusivo = 0.0
    amostras_validas = 0
    inconclusivas = 0

    for indice, (momento, medicao) in enumerate(ordenadas):
        if momento > fim:
            break
        proximo = (ordenadas[indice + 1][0]
                   if indice + 1 < len(ordenadas) else None)
        # Contagem de amostras é da janela; uma medição imediatamente
        # anterior pode cobrir o começo dela, mas não é amostra da janela.
        if inicio <= momento <= fim:
            if medicao.get("status") in STATUS_CONCLUSIVOS:
                amostras_validas += 1
            else:
                inconclusivas += 1

        segmento_inicio = max(momento, inicio)
        segmento_fim = min(momento + teto, fim)
        if proximo is not None:
            segmento_fim = min(segmento_fim, proximo)
        duracao = max(0.0, (segmento_fim - segmento_inicio).total_seconds())
        if duracao <= 0:
            continue
        status = medicao.get("status")
        if status in STATUS_NO_AR:
            tempo_no_ar += duracao
        elif status == "fora_do_ar":
            tempo_fora += duracao
        else:
            tempo_inconclusivo += duracao

    tempo_observado = tempo_no_ar + tempo_fora
    janela_s = janela.total_seconds()
    cobertura = tempo_observado / janela_s if janela_s else 0.0
    disp = tempo_no_ar / tempo_observado if tempo_observado else None
    provisorio = cobertura < cobertura_minima
    if disp is None:
        error_budget = None
        error_budget_s = None
        dentro = None
    else:
        orcamento_s = (1 - slo_alvo) * tempo_observado
        error_budget_s = max(0.0, orcamento_s - tempo_fora)
        error_budget = (error_budget_s / orcamento_s
                        if orcamento_s else 0.0)
        dentro = None if provisorio else disp >= slo_alvo

    return {
        "tipo": "temporal",
        "disponibilidade": round(disp, 6) if disp is not None else None,
        "disponibilidade_temporal": (
            round(disp, 6) if disp is not None else None),
        "janela_dias": janela_dias,
        "inicio_janela": inicio.isoformat(timespec="seconds"),
        "fim_janela": fim.isoformat(timespec="seconds"),
        "teto_cobertura_min": teto_cobertura_min,
        "tempo_janela_s": round(janela_s, 3),
        "tempo_observado_s": round(tempo_observado, 3),
        "tempo_no_ar_s": round(tempo_no_ar, 3),
        "tempo_fora_s": round(tempo_fora, 3),
        "tempo_inconclusivo_s": round(tempo_inconclusivo, 3),
        "tempo_nao_observado_s": round(
            max(0.0, janela_s - tempo_observado), 3),
        "cobertura": round(cobertura, 6),
        "cobertura_minima": cobertura_minima,
        "provisorio": provisorio,
        "rotulo_confianca": (
            "provisório — cobertura insuficiente" if provisorio
            else "cobertura suficiente"),
        "amostras_validas": amostras_validas,
        "inconclusivas": inconclusivas,
        "error_budget_restante": (
            round(error_budget, 6) if error_budget is not None else None),
        "error_budget_restante_s": (
            round(error_budget_s, 3)
            if error_budget_s is not None else None),
        "slo_alvo": slo_alvo,
        "dentro_do_slo": dentro,
    }


def disponibilidade_temporal_agregada(
        por_servico: dict[str, list[dict]], *,
        agora: datetime | None = None,
        janela_dias: float = JANELA_SLO_DIAS,
        teto_cobertura_min: float = TETO_COBERTURA_AMOSTRA_MIN,
        slo_alvo: float = SLO_ALVO,
        cobertura_minima: float = COBERTURA_MINIMA_SLO) -> dict:
    """Agrega tempo observado de vários serviços sem média simples.

    Cada segundo observado pesa igual; serviços sem tempo conclusivo
    não entram como zero. A cobertura agregada é a média da cobertura
    dos serviços considerados, para um serviço muito observado não
    esconder outro sem observação.
    """
    if agora is None:
        momentos = [_momento_seguro(m)
                    for medicoes in por_servico.values()
                    for m in medicoes]
        momentos = [m for m in momentos if m is not None]
        agora = max(momentos) if momentos else None
    leituras = [
        disponibilidade_temporal(
            medicoes, agora=agora, janela_dias=janela_dias,
            teto_cobertura_min=teto_cobertura_min, slo_alvo=slo_alvo,
            cobertura_minima=cobertura_minima)
        for medicoes in por_servico.values()
    ]
    com_tempo = [l for l in leituras if l["tempo_observado_s"] > 0]
    tempo_observado = sum(l["tempo_observado_s"] for l in com_tempo)
    tempo_no_ar = sum(l["tempo_no_ar_s"] for l in com_tempo)
    tempo_fora = sum(l["tempo_fora_s"] for l in com_tempo)
    cobertura = (sum(l["cobertura"] for l in leituras) / len(leituras)
                 if leituras else 0.0)
    disp = tempo_no_ar / tempo_observado if tempo_observado else None
    provisorio = cobertura < cobertura_minima
    if disp is None:
        error_budget = None
        dentro = None
    else:
        orcamento_s = (1 - slo_alvo) * tempo_observado
        error_budget = (max(0.0, orcamento_s - tempo_fora) / orcamento_s
                        if orcamento_s else 0.0)
        dentro = None if provisorio else disp >= slo_alvo
    return {
        "tipo": "temporal_agregada",
        "disponibilidade": round(disp, 6) if disp is not None else None,
        "disponibilidade_temporal": (
            round(disp, 6) if disp is not None else None),
        "servicos_considerados": len(leituras),
        "servicos_com_tempo_observado": len(com_tempo),
        "janela_dias": janela_dias,
        "tempo_observado_s": round(tempo_observado, 3),
        "tempo_no_ar_s": round(tempo_no_ar, 3),
        "tempo_fora_s": round(tempo_fora, 3),
        "cobertura": round(cobertura, 6),
        "cobertura_minima": cobertura_minima,
        "provisorio": provisorio,
        "rotulo_confianca": (
            "provisório — cobertura insuficiente" if provisorio
            else "cobertura suficiente"),
        "error_budget_restante": (
            round(error_budget, 6) if error_budget is not None else None),
        "slo_alvo": slo_alvo,
        "dentro_do_slo": dentro,
    }


def ranking(medicoes: list[dict], nomes: dict[str, str], *,
            agora: datetime | None = None,
            janela_dias: float = JANELA_SLO_DIAS) -> list[dict]:
    """Ranking pela disponibilidade temporal de 30 dias.

    Empates usam cobertura e depois latência mediana. A disponibilidade
    por amostras vai junto, rotulada, para auditoria/comparação.
    """
    por_servico: dict[str, list[dict]] = defaultdict(list)
    for m in medicoes:
        por_servico[m["servico_id"]].append(m)
    if agora is None:
        momentos = [_momento_seguro(m) for m in medicoes]
        momentos = [m for m in momentos if m is not None]
        agora = max(momentos) if momentos else None
    linhas = []
    for sid, ms in por_servico.items():
        temporal = disponibilidade_temporal(
            ms, agora=agora, janela_dias=janela_dias)
        amostras = disponibilidade(ms)
        lat = [m["latencia_ms"] for m in ms
               if m.get("status") in STATUS_NO_AR
               and m.get("latencia_ms") is not None]
        linhas.append({
            "servico_id": sid,
            "nome": nomes.get(sid, sid),
            **temporal,
            "disponibilidade_amostras": amostras["disponibilidade"],
            "error_budget_amostras": amostras["error_budget_restante"],
            "amostras_validas_total": amostras["amostras_validas"],
            "inconclusivas_total": amostras["inconclusivas"],
            "latencia_mediana_ms": (round(statistics.median(lat), 1)
                                    if lat else None),
            "total_medicoes": len(ms),
        })
    linhas.sort(key=lambda l: (
        l["disponibilidade"] is None,
        -(l["disponibilidade"] or 0),
        -l["cobertura"],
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
