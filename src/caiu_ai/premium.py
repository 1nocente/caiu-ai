"""Página “Visualização premium” do Caiu Aí?.

É uma leitura visual do histórico já registrado (medições versionadas ou
exemplo sintético rotulado), não uma sondagem ao vivo. A página reutiliza
as regras do projeto: bloqueado/desconhecido são inconclusivos, latência
de bloqueio não representa desempenho e disponibilidade é temporal
(30 dias até a última coleta registrada, ponderada pelo tempo
observado, com cobertura explícita).
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from html import escape
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import plotly.graph_objects as go
import streamlit as st

from caiu_ai.analise import (
    disponibilidade_temporal,
    disponibilidade_temporal_agregada,
    ranking,
)
from caiu_ai.apresentacao import fmt_latencia, fmt_momento_br, fmt_percentual
from caiu_ai.catalogo import CATEGORIAS, SERVICOS
from caiu_ai.dados import ultima_por_servico
from caiu_ai.incidentes import detectar_incidentes

FUSO_BR = ZoneInfo("America/Sao_Paulo")
JANELA_LOTE_LEGADO_S = 60
STATUS_VALIDOS = (
    "operacional",
    "degradado",
    "fora_do_ar",
    "bloqueado",
    "desconhecido",
)
ROTULOS_STATUS = {
    "operacional": "OPERACIONAL",
    "degradado": "DEGRADADO",
    "fora_do_ar": "FORA DO AR",
    "bloqueado": "BLOQUEADO",
    "desconhecido": "DESCONHECIDO",
}
CORES_STATUS = {
    "operacional": "#00d084",
    "degradado": "#ffb800",
    "fora_do_ar": "#ff3131",
    "bloqueado": "#9b5de5",
    "desconhecido": "#7d8aa0",
}
# Ordem numérica apenas para a escala discreta do heatmap.
CODIGOS_STATUS = {
    "fora_do_ar": 0,
    "desconhecido": 1,
    "bloqueado": 2,
    "degradado": 3,
    "operacional": 4,
}
NOMES = {servico.id: servico.nome for servico in SERVICOS}
CATEGORIAS_POR_SERVICO = {
    servico.id: servico.categoria for servico in SERVICOS
}

# Todo o CSS é prefixado com ``premium-``. Não há regra para html, body,
# .stApp nem seletores genéricos do Streamlit, para a página não alterar
# visualmente as demais páginas depois de ser visitada.
CSS_PREMIUM = """
<style>
.premium-pagina {
  --premium-primaria: #00d4ff;
  --premium-secundaria: #9b5de5;
  --premium-texto: #e8eef7;
  --premium-muted: #9db0c9;
  --premium-card: rgba(16, 24, 38, .78);
  --premium-borda: rgba(0, 212, 255, .22);
  color: var(--premium-texto);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
.premium-hero {
  position: relative;
  overflow: hidden;
  padding: 2.4rem 1.4rem 1.8rem;
  margin-bottom: 1.2rem;
  border: 1px solid var(--premium-borda);
  border-radius: 20px;
  background:
    radial-gradient(circle at 12% 18%, rgba(155,93,229,.28), transparent 46%),
    radial-gradient(circle at 88% 82%, rgba(0,212,255,.20), transparent 46%),
    linear-gradient(135deg, rgba(17,24,39,.96), rgba(8,15,28,.96));
  box-shadow: 0 14px 38px rgba(0,0,0,.32);
}
.premium-hero::before {
  content: "";
  position: absolute;
  inset: -65%;
  background: conic-gradient(from 90deg, transparent, rgba(0,212,255,.08), transparent);
  animation: premium-girar 16s linear infinite;
  pointer-events: none;
}
.premium-hero > * { position: relative; z-index: 1; }
.premium-titulo {
  margin: 0 0 .45rem;
  font-size: clamp(1.8rem, 4vw, 2.6rem);
  font-weight: 850;
  letter-spacing: -.04em;
  background: linear-gradient(90deg, #fff, var(--premium-primaria), #c77dff);
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
}
.premium-subtitulo { margin: 0; color: var(--premium-muted); line-height: 1.55; }
.premium-fonte {
  display: flex;
  flex-wrap: wrap;
  gap: .45rem 1rem;
  margin-top: 1rem;
  color: var(--premium-muted);
  font-size: .9rem;
}
.premium-fonte strong { color: #fff; }
.premium-kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
  gap: .9rem;
  margin: 1rem 0 1.4rem;
}
.premium-kpi-card, .premium-card, .premium-servico-card {
  border: 1px solid var(--premium-borda);
  border-radius: 16px;
  background: var(--premium-card);
  box-shadow: 0 10px 28px rgba(0,0,0,.24);
}
.premium-kpi-card { padding: 1rem; }
.premium-kpi-rotulo {
  color: var(--premium-muted);
  font-size: .72rem;
  font-weight: 800;
  letter-spacing: .08em;
  text-transform: uppercase;
}
.premium-kpi-valor { margin: .35rem 0 .15rem; font-size: 1.85rem; font-weight: 850; line-height: 1.1; }
.premium-kpi-sub { margin: 0; color: var(--premium-muted); font-size: .82rem; line-height: 1.4; }
.premium-card { padding: 1rem 1.1rem; margin-bottom: .8rem; }
.premium-card-titulo {
  display: flex;
  align-items: center;
  gap: .55rem;
  margin: 0 0 .45rem;
  color: var(--premium-muted);
  font-size: .82rem;
  font-weight: 800;
  letter-spacing: .08em;
  text-transform: uppercase;
}
.premium-pulso {
  width: 8px; height: 8px; border-radius: 50%;
  background: var(--premium-primaria);
  box-shadow: 0 0 10px var(--premium-primaria);
  animation: premium-pulso 2s infinite;
}
.premium-nota { color: var(--premium-muted); font-size: .86rem; line-height: 1.5; }
.premium-secao {
  margin: 2rem 0 1rem;
  padding-bottom: .45rem;
  border-bottom: 1px solid var(--premium-borda);
  font-size: 1.28rem;
  font-weight: 850;
}
.premium-servico-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: .8rem 1rem;
  padding: .95rem 1.05rem;
  margin-bottom: .7rem;
}
.premium-servico-info { flex: 1 1 280px; min-width: 0; }
.premium-servico-nome { color: #fff; font-weight: 850; text-decoration: none; }
.premium-servico-nome:hover { color: var(--premium-primaria); }
.premium-meta { margin-top: .2rem; color: var(--premium-muted); font-size: .8rem; line-height: 1.45; overflow-wrap: anywhere; }
.premium-servico-leitura {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: .55rem .8rem;
  color: var(--premium-muted);
  font-size: .82rem;
}
.premium-badge {
  display: inline-block;
  padding: .24rem .58rem;
  border-radius: 999px;
  font-size: .66rem;
  font-weight: 850;
  letter-spacing: .05em;
  white-space: nowrap;
}
.premium-status-operacional { color: #00d084; border: 1px solid rgba(0,208,132,.45); background: rgba(0,208,132,.12); }
.premium-status-degradado { color: #ffb800; border: 1px solid rgba(255,184,0,.45); background: rgba(255,184,0,.12); }
.premium-status-fora_do_ar { color: #ff5a5a; border: 1px solid rgba(255,49,49,.45); background: rgba(255,49,49,.12); }
.premium-status-bloqueado { color: #c77dff; border: 1px solid rgba(155,93,229,.5); background: rgba(155,93,229,.14); }
.premium-status-desconhecido { color: #a8b6c9; border: 1px solid rgba(125,138,160,.5); background: rgba(125,138,160,.14); }
.premium-incidente { padding: .75rem 0; border-bottom: 1px solid rgba(255,255,255,.07); }
.premium-incidente:last-child { border-bottom: 0; }
.premium-incidente-topo {
  display: flex; justify-content: space-between; align-items: center;
  flex-wrap: wrap; gap: .5rem; margin-bottom: .3rem;
}
.premium-rodape {
  margin-top: 2.4rem;
  padding-top: 1.2rem;
  border-top: 1px solid rgba(255,255,255,.09);
  color: var(--premium-muted);
  font-size: .84rem;
  line-height: 1.6;
}
@keyframes premium-girar { to { transform: rotate(360deg); } }
@keyframes premium-pulso {
  0%, 100% { opacity: 1; transform: scale(1); }
  50% { opacity: .55; transform: scale(1.3); }
}
</style>
"""


def _status_valido(status: object) -> str:
    return status if status in STATUS_VALIDOS else "desconhecido"


def _momento(medicao: dict) -> datetime:
    momento = datetime.fromisoformat(str(medicao["coletado_em"]))
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento


def agrupar_por_servico(medicoes: list[dict]) -> dict[str, list[dict]]:
    """Agrupa uma única vez para KPIs, disponibilidade e detalhe."""
    agrupadas: dict[str, list[dict]] = defaultdict(list)
    for medicao in medicoes:
        agrupadas[medicao["servico_id"]].append(medicao)
    return dict(agrupadas)


def resumo_temporal(por_servico: dict[str, list[dict]]) -> dict:
    """Resumo temporal agregado; cada segundo observado pesa igual."""
    return disponibilidade_temporal_agregada(por_servico)


def disponibilidade_media(
    por_servico: dict[str, list[dict]],
) -> tuple[float | None, int]:
    """Compatibilidade de nome: agregada temporal, não média simples.

    Retorna (disponibilidade temporal agregada, serviços com tempo
    conclusivo observado).
    """
    resumo = resumo_temporal(por_servico)
    return resumo["disponibilidade"], resumo["servicos_com_tempo_observado"]


def dados_latencia_por_hora(medicoes: list[dict]) -> list[dict]:
    """Mediana horária só de respostas operacional/degradado."""
    por_hora: dict[datetime, list[float]] = defaultdict(list)
    for medicao in medicoes:
        if medicao.get("status") not in ("operacional", "degradado"):
            continue
        latencia = medicao.get("latencia_ms")
        if latencia is None or isinstance(latencia, bool):
            continue
        try:
            valor = float(latencia)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(valor):
            continue
        hora = _momento(medicao).astimezone(FUSO_BR).replace(
            minute=0, second=0, microsecond=0
        )
        por_hora[hora].append(valor)
    return [
        {
            "hora": hora,
            "rotulo": hora.strftime("%d/%m %H:%M"),
            "latencia_mediana_ms": statistics.median(valores),
            "amostras": len(valores),
        }
        for hora, valores in sorted(por_hora.items())
    ]


def _lotes_de_coleta(medicoes: list[dict]) -> list[dict]:
    """Reconstrói lotes por coleta_id ou janela curta no legado.

    Cada lote guarda no máximo uma medição por serviço (a mais recente),
    evitando colunas esparsas por timestamp exato de cada sondagem.
    """
    lotes: list[dict] = []
    por_coleta_id: dict[str, dict] = {}
    ultimo_legado: dict | None = None

    for medicao in sorted(medicoes, key=lambda m: (_momento(m), m["servico_id"])):
        momento = _momento(medicao)
        coleta_id = medicao.get("coleta_id")
        if coleta_id:
            lote = por_coleta_id.get(str(coleta_id))
            if lote is None:
                lote = {"inicio": momento, "medicoes": {}}
                por_coleta_id[str(coleta_id)] = lote
                lotes.append(lote)
            ultimo_legado = None
        else:
            if (
                ultimo_legado is None
                or (momento - ultimo_legado["inicio"]).total_seconds()
                > JANELA_LOTE_LEGADO_S
            ):
                ultimo_legado = {"inicio": momento, "medicoes": {}}
                lotes.append(ultimo_legado)
            lote = ultimo_legado

        lote["inicio"] = min(lote["inicio"], momento)
        atual = lote["medicoes"].get(medicao["servico_id"])
        if atual is None or momento >= _momento(atual):
            lote["medicoes"][medicao["servico_id"]] = medicao

    return sorted(lotes, key=lambda lote: lote["inicio"])


def dados_heatmap(
    medicoes: list[dict],
    ultimas: dict[str, dict] | None = None,
    limite_coletas: int = 24,
) -> dict:
    """Matriz segura do heatmap, com ``None`` para célula sem medição."""
    ultimas = ultimas or ultima_por_servico(medicoes)
    lotes = _lotes_de_coleta(medicoes)[-limite_coletas:]
    peso_status = {
        "fora_do_ar": 0,
        "bloqueado": 1,
        "desconhecido": 2,
        "degradado": 3,
        "operacional": 4,
    }
    servicos = sorted(
        SERVICOS,
        key=lambda servico: (
            peso_status[_status_valido(ultimas.get(servico.id, {}).get("status"))],
            servico.categoria,
            servico.nome.lower(),
        ),
    )
    rotulos = [
        lote["inicio"].astimezone(FUSO_BR).strftime("%d/%m %H:%M:%S")
        for lote in lotes
    ]
    valores: list[list[int | None]] = []
    textos: list[list[str]] = []
    for servico in servicos:
        linha_valores: list[int | None] = []
        linha_textos: list[str] = []
        for lote in lotes:
            medicao = lote["medicoes"].get(servico.id)
            if medicao is None:
                linha_valores.append(None)
                linha_textos.append("SEM MEDIÇÃO NESTE LOTE")
            else:
                status = _status_valido(medicao.get("status"))
                linha_valores.append(CODIGOS_STATUS[status])
                linha_textos.append(ROTULOS_STATUS[status])
        valores.append(linha_valores)
        textos.append(linha_textos)
    return {
        "servico_ids": [servico.id for servico in servicos],
        "servicos": [servico.nome for servico in servicos],
        "coletas": rotulos,
        "valores": valores,
        "textos": textos,
    }


def _layout(fig: go.Figure, altura: int) -> go.Figure:
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": "#cbd5e1", "family": "Arial, sans-serif"},
        margin={"l": 10, "r": 10, "t": 42, "b": 10},
        height=altura,
    )
    return fig


def figura_disponibilidade_media(
    valor: float | None, cobertura: float | None = None,
    provisorio: bool = False,
) -> go.Figure:
    """Gauge temporal agregado; 99% é alvo, cobertura vem no título."""
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number" if valor is not None else "gauge",
            value=0 if valor is None else valor * 100,
            number={"suffix": "%", "font": {"size": 34, "color": "#e8eef7"}},
            title={
                "text": (
                    "Disponibilidade temporal agregada (30 dias)"
                    + (" — provisória" if provisorio else "")
                    + (
                        f" · cobertura {cobertura * 100:.1f}%".replace(".", ",")
                        if cobertura is not None else ""
                    )
                ),
                "font": {"size": 14, "color": "#9db0c9"},
            },
            gauge={
                "axis": {"range": [0, 100], "tickcolor": "#2a3b4f"},
                "bar": {"color": "#00d4ff"},
                "bgcolor": "#0b121e",
                "borderwidth": 1,
                "bordercolor": "#1e2a3a",
                "steps": [
                    {"range": [0, 90], "color": "rgba(255,49,49,.22)"},
                    {"range": [90, 99], "color": "rgba(255,184,0,.22)"},
                    {"range": [99, 100], "color": "rgba(0,208,132,.25)"},
                ],
                "threshold": {"line": {"color": "#fff", "width": 3}, "value": 99},
            },
        )
    )
    if valor is None:
        fig.add_annotation(
            text="sem tempo conclusivo observado",
            x=0.5,
            y=0.42,
            showarrow=False,
            font={"size": 16, "color": "#9db0c9"},
        )
    return _layout(fig, 270)


def figura_status_por_categoria(ultimas: dict[str, dict]) -> go.Figure:
    fig = go.Figure()
    for status in STATUS_VALIDOS:
        quantidades = []
        for categoria in CATEGORIAS:
            quantidades.append(
                sum(
                    1
                    for servico in SERVICOS
                    if servico.categoria == categoria
                    and _status_valido(ultimas.get(servico.id, {}).get("status"))
                    == status
                )
            )
        fig.add_trace(
            go.Bar(
                name=ROTULOS_STATUS[status].title(),
                x=list(CATEGORIAS),
                y=quantidades,
                marker_color=CORES_STATUS[status],
                text=quantidades,
                textposition="inside",
                hovertemplate=(
                    "<b>%{x}</b><br>"
                    f"{ROTULOS_STATUS[status]}: %{{y}} serviço(s)<extra></extra>"
                ),
            )
        )
    fig.update_layout(
        barmode="stack",
        title="Status da última coleta registrada, por categoria",
        legend_title_text="Status",
        xaxis={"tickangle": -18, "tickfont": {"size": 11}},
        yaxis={"gridcolor": "#1e2a3a", "title": "Serviços", "dtick": 1},
    )
    return _layout(fig, 340)


def figura_latencia_por_hora(medicoes: list[dict]) -> go.Figure:
    dados = dados_latencia_por_hora(medicoes)
    fig = go.Figure()
    if dados:
        fig.add_trace(
            go.Scatter(
                x=[item["rotulo"] for item in dados],
                y=[item["latencia_mediana_ms"] for item in dados],
                customdata=[item["amostras"] for item in dados],
                mode="lines+markers",
                line={"color": "#00d4ff", "width": 2.5},
                marker={
                    "size": 6,
                    "color": "#9b5de5",
                    "line": {"width": 1, "color": "#fff"},
                },
                hovertemplate=(
                    "%{x} (Brasília)<br>mediana: %{y:.0f} ms<br>"
                    "amostras: %{customdata}<extra></extra>"
                ),
            )
        )
    else:
        fig.add_annotation(
            text="sem latência operacional/degradada no histórico",
            x=0.5,
            y=0.5,
            showarrow=False,
            font={"color": "#9db0c9"},
        )
    fig.update_layout(
        title="Latência mediana por hora (Brasília)",
        xaxis={"gridcolor": "#1e2a3a", "title": "Hora da coleta"},
        yaxis={
            "gridcolor": "#1e2a3a",
            "title": "Latência mediana (ms)",
            "rangemode": "tozero",
        },
    )
    return _layout(fig, 310)


def figura_heatmap_status(
    medicoes: list[dict], ultimas: dict[str, dict] | None = None
) -> go.Figure:
    dados = dados_heatmap(medicoes, ultimas)
    cores = [
        CORES_STATUS["fora_do_ar"],
        CORES_STATUS["desconhecido"],
        CORES_STATUS["bloqueado"],
        CORES_STATUS["degradado"],
        CORES_STATUS["operacional"],
    ]
    escala_discreta = []
    for indice, cor in enumerate(cores):
        escala_discreta.extend(
            [[indice / len(cores), cor], [(indice + 1) / len(cores), cor]]
        )
    fig = go.Figure(
        data=go.Heatmap(
            z=dados["valores"],
            x=dados["coletas"],
            y=dados["servicos"],
            customdata=dados["textos"],
            colorscale=escala_discreta,
            zmin=-0.5,
            zmax=4.5,
            showscale=False,
            hoverongaps=False,
            hovertemplate="<b>%{y}</b><br>%{x} (Brasília)<br>%{customdata}<extra></extra>",
        )
    )
    if not dados["coletas"]:
        fig.add_annotation(
            text="sem coletas registradas",
            x=0.5,
            y=0.5,
            showarrow=False,
            font={"color": "#9db0c9"},
        )
    fig.update_layout(
        title="Heatmap de status por lote de coleta (Brasília)",
        xaxis={"tickangle": -45, "tickfont": {"size": 8}, "gridcolor": "#111923"},
        yaxis={
            "tickfont": {"size": 10},
            "gridcolor": "#111923",
            "autorange": "reversed",
        },
    )
    return _layout(fig, 520)


def _badge_html(status: object) -> str:
    status = _status_valido(status)
    return (
        f'<span class="premium-badge premium-status-{status}">'
        f"{ROTULOS_STATUS[status]}</span>"
    )


def _kpi_html(rotulo: str, valor: object, sub: str, cor: str) -> str:
    return (
        '<div class="premium-kpi-card">'
        f'<div class="premium-kpi-rotulo">{escape(rotulo)}</div>'
        f'<div class="premium-kpi-valor" style="color:{cor}">{escape(str(valor))}</div>'
        f'<div class="premium-kpi-sub">{escape(sub)}</div>'
        "</div>"
    )


def kpis_html(
    ultimas: dict[str, dict], media: float | None, servicos_com_dados: int,
    cobertura: float | None = None, provisorio: bool = False,
) -> str:
    contagem = {status: 0 for status in STATUS_VALIDOS}
    for medicao in ultimas.values():
        contagem[_status_valido(medicao.get("status"))] += 1
    total_catalogo = len(SERVICOS)
    sem_ultima = max(0, total_catalogo - len(ultimas))
    contagem["desconhecido"] += sem_ultima
    media_texto = fmt_percentual(media) if media is not None else "sem dados"
    cards = [
        _kpi_html(
            "Operacionais",
            contagem["operacional"],
            f"de {total_catalogo} no catálogo · última coleta registrada",
            CORES_STATUS["operacional"],
        ),
        _kpi_html(
            "Degradados",
            contagem["degradado"],
            "responderam acima do limiar ou com TLS expirado",
            CORES_STATUS["degradado"],
        ),
        _kpi_html(
            "Fora do ar",
            contagem["fora_do_ar"],
            "sinal conclusivo na última coleta registrada",
            CORES_STATUS["fora_do_ar"],
        ),
        _kpi_html(
            "Bloqueados",
            contagem["bloqueado"],
            "anti-bot/verificação — não é queda confirmada",
            CORES_STATUS["bloqueado"],
        ),
        _kpi_html(
            "Desconhecidos",
            contagem["desconhecido"],
            "resultado inconclusivo ou sem última medição",
            CORES_STATUS["desconhecido"],
        ),
        _kpi_html(
            "Disponibilidade temporal",
            media_texto,
            (
                f"30 dias · {servicos_com_dados} serviço(s) com tempo observado"
                f" · cobertura {fmt_percentual(cobertura)}"
                + (" · provisória" if provisorio else "")
            ),
            "#00d4ff",
        ),
    ]
    return '<div class="premium-kpi-grid">' + "".join(cards) + "</div>"


def ranking_html(linhas: list[dict], limite: int = 12) -> str:
    if not linhas:
        return (
            '<div class="premium-card"><p class="premium-nota">'
            "Sem medições suficientes para montar o ranking.</p></div>"
        )
    cards = []
    for posicao, linha in enumerate(linhas[:limite], start=1):
        disp = linha.get("disponibilidade")
        if disp is None:
            classe = "desconhecido"
            disp_texto = "sem dados"
        elif disp >= 0.99:
            classe = "operacional"
            disp_texto = fmt_percentual(disp, 2)
        elif disp >= 0.90:
            classe = "degradado"
            disp_texto = fmt_percentual(disp, 2)
        else:
            classe = "fora_do_ar"
            disp_texto = fmt_percentual(disp, 2)
        budget = linha.get("error_budget_restante")
        budget_texto = fmt_percentual(budget) if budget is not None else "sem dados"
        medalha = {1: "🥇", 2: "🥈", 3: "🥉"}.get(posicao, f"{posicao:02d}")
        cards.append(
            '<div class="premium-servico-card">'
            '<div class="premium-servico-info">'
            f'<div class="premium-servico-nome">{medalha} {escape(str(linha.get("nome", linha.get("servico_id", ""))))}</div>'
            f'<div class="premium-meta">{escape(CATEGORIAS_POR_SERVICO.get(linha.get("servico_id"), ""))} · '
            f'temporal 30 dias · cobertura {escape(fmt_percentual(linha.get("cobertura")))} · '
            f'{escape(str(linha.get("rotulo_confianca", "leitura temporal")))} · '
            f'amostras {escape(fmt_percentual(linha.get("disponibilidade_amostras"), 2))} · '
            f'latência mediana {escape(fmt_latencia(linha.get("latencia_mediana_ms")))} · '
            f'{linha.get("amostras_validas", 0)} conclusiva(s) na janela · '
            f'{linha.get("inconclusivas", 0)} inconclusiva(s)</div>'
            "</div>"
            '<div class="premium-servico-leitura">'
            f'<span class="premium-badge premium-status-{classe}">{escape(disp_texto)}</span>'
            f'<span>error budget temporal: {escape(budget_texto)}</span>'
            "</div></div>"
        )
    return "".join(cards)


def incidentes_html(medicoes: list[dict], limite: int = 12) -> str:
    incidentes = detectar_incidentes(medicoes)
    if not incidentes:
        return (
            '<div class="premium-card"><p class="premium-nota">'
            "Nenhum incidente confirmado no histórico carregado. Incidente "
            "exige 2 medições conclusivas fora do ar sem resposta válida "
            "entre elas.</p></div>"
        )
    itens = []
    for incidente in incidentes[:limite]:
        aberto = incidente.get("status") == "aberto"
        sem_recuperacao = bool(
            aberto and incidente.get("sem_recuperacao_confirmada"))
        fim = (
            fmt_momento_br(incidente["fim"])
            if incidente.get("fim")
            else "sem recuperação confirmada" if sem_recuperacao
            else "em andamento"
        )
        estado = (
            "ABERTO — SEM RECUPERAÇÃO CONFIRMADA" if sem_recuperacao
            else "ABERTO" if aberto else "RESOLVIDO")
        itens.append(
            '<div class="premium-incidente">'
            '<div class="premium-incidente-topo">'
            f'<strong>{escape(NOMES.get(incidente["servico_id"], incidente["servico_id"]))}</strong>'
            f'<span class="premium-badge premium-status-{"fora_do_ar" if aberto else "operacional"}">'
            f'{escape(estado)}</span></div>'
            f'<div class="premium-meta">Início: {escape(fmt_momento_br(incidente["inicio"]))} · '
            f'Fim: {escape(fim)} · {incidente.get("medicoes_fora", 0)} medição(ões) fora do ar · '
            f'última evidência conclusiva: '
            f'{escape(fmt_momento_br(incidente.get("ultima_evidencia_conclusiva")))} · '
            f'{incidente.get("medicoes_inconclusivas_apos_abertura", 0)} '
            f'inconclusiva(s) após a abertura</div>'
            f'<div class="premium-meta">{escape(str(incidente.get("motivo", "")))}</div>'
            "</div>"
        )
    return '<div class="premium-card">' + "".join(itens) + "</div>"


def render_premium(
    medicoes: list[dict],
    usando_exemplo: bool,
    ultimas: dict[str, dict] | None = None,
) -> None:
    """Renderiza a página premium a partir do histórico registrado."""
    st.markdown(CSS_PREMIUM, unsafe_allow_html=True)
    ultimas = ultimas if ultimas is not None else ultima_por_servico(medicoes)
    por_servico = agrupar_por_servico(medicoes)
    disp_por_servico = {
        servico.id: disponibilidade_temporal(por_servico.get(servico.id, []))
        for servico in SERVICOS
    }
    resumo = resumo_temporal(por_servico)
    media = resumo["disponibilidade"]
    servicos_com_dados = resumo["servicos_com_tempo_observado"]
    ultimo_carimbo = max((m["coletado_em"] for m in medicoes), default=None)
    fonte = (
        "exemplo sintético rotulado"
        if usando_exemplo
        else "histórico real registrado em JSONL"
    )
    ultima_texto = (
        fmt_momento_br(ultimo_carimbo) if ultimo_carimbo else "sem coleta registrada"
    )

    st.markdown(
        '<div class="premium-pagina">'
        '<section class="premium-hero">'
        '<h2 class="premium-titulo">Visualização premium</h2>'
        '<p class="premium-subtitulo">Leitura visual do histórico registrado: '
        "status, latência, disponibilidade temporal de 30 dias, ranking e incidentes. "
        "Esta página não faz sondagem ao vivo; a verificação ao vivo fica na "
        "Visão geral.</p>"
        '<div class="premium-fonte">'
        f'<span>Última coleta registrada: <strong>{escape(ultima_texto)}</strong></span>'
        f'<span>Fonte: <strong>{escape(fonte)}</strong></span>'
        "<span>A coleta agendada pode atrasar ou ter lacunas.</span>"
        "</div></section></div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="premium-pagina">'
        + kpis_html(
            ultimas, media, servicos_com_dados,
            cobertura=resumo["cobertura"],
            provisorio=resumo["provisorio"])
        + "</div>",
        unsafe_allow_html=True,
    )

    coluna_gauge, coluna_categorias = st.columns([1.05, 1], gap="medium")
    with coluna_gauge:
        st.markdown(
            '<div class="premium-pagina"><div class="premium-card">'
            '<div class="premium-card-titulo"><span class="premium-pulso"></span>'
            "Disponibilidade temporal agregada · SLO de referência de 99%</div>"
            '<p class="premium-nota">Janela deslizante de 30 dias até a '
            "última coleta registrada. Cada segundo conclusivo observado "
            "pesa igual; não é média simples de percentuais. Gaps e "
            "bloqueado/desconhecido viram tempo não observado e reduzem a "
            "cobertura"
            + (" — cobertura atual insuficiente, leitura provisória."
               if resumo["provisorio"] else ".")
            + "</p>"
            "</div></div>",
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            figura_disponibilidade_media(
                media, cobertura=resumo["cobertura"],
                provisorio=resumo["provisorio"]),
            width="stretch",
            key="premium-gauge-disponibilidade",
        )
    with coluna_categorias:
        st.markdown(
            '<div class="premium-pagina"><div class="premium-card">'
            '<div class="premium-card-titulo"><span class="premium-pulso"></span>'
            "Status por categoria</div>"
            '<p class="premium-nota">Contagem da última medição registrada '
            "de cada serviço, não uma leitura ao vivo.</p>"
            "</div></div>",
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            figura_status_por_categoria(ultimas),
            width="stretch",
            key="premium-status-categorias",
        )

    coluna_latencia, coluna_heatmap = st.columns([1, 1.25], gap="medium")
    with coluna_latencia:
        st.markdown(
            '<div class="premium-pagina"><div class="premium-card">'
            '<div class="premium-card-titulo"><span class="premium-pulso"></span>'
            "Latência histórica</div>"
            '<p class="premium-nota">Só medições operacionais/degradadas; '
            "bloqueado, desconhecido e fora do ar ficam fora da mediana.</p>"
            "</div></div>",
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            figura_latencia_por_hora(medicoes),
            width="stretch",
            key="premium-latencia-hora",
        )
    with coluna_heatmap:
        st.markdown(
            '<div class="premium-pagina"><div class="premium-card">'
            '<div class="premium-card-titulo"><span class="premium-pulso"></span>'
            "Heatmap por lote</div>"
            '<p class="premium-nota">Colunas são lotes de coleta '
            "(<code>coleta_id</code> ou janela curta no histórico legado); "
            "célula vazia significa sem medição daquele serviço no lote.</p>"
            "</div></div>",
            unsafe_allow_html=True,
        )
        st.plotly_chart(
            figura_heatmap_status(medicoes, ultimas),
            width="stretch",
            key="premium-heatmap-status",
        )

    st.markdown(
        '<div class="premium-pagina"><div class="premium-secao">'
        "Ranking de confiabilidade</div>"
        '<p class="premium-nota">Disponibilidade temporal de 30 dias '
        "ponderada pelo tempo observado; bloqueado/desconhecido e gaps "
        "reduzem cobertura, não viram sucesso nem queda. Sem tempo "
        "conclusivo observado, o valor é sem dados, não zero.</p></div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="premium-pagina">'
        + ranking_html(ranking(medicoes, NOMES))
        + "</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="premium-pagina"><div class="premium-secao">'
        "Serviços monitorados</div></div>",
        unsafe_allow_html=True,
    )
    busca = st.text_input(
        "🔎 Buscar serviço ou categoria",
        value="",
        placeholder="Ex.: Pix, gov.br, Netflix…",
        key="premium-busca-servico",
    ).strip().lower()
    servicos = [
        servico
        for servico in SERVICOS
        if not busca
        or busca in servico.nome.lower()
        or busca in servico.id
        or busca in servico.categoria.lower()
    ]
    if not servicos:
        st.info("Nenhum serviço monitorado com esse nome ainda.")
    cards = []
    for servico in servicos:
        medicao = ultimas.get(servico.id, {})
        disp_info = disp_por_servico[servico.id]
        disp = disp_info["disponibilidade"]
        disp_texto = fmt_percentual(disp, 2) if disp is not None else "sem dados"
        cobertura_texto = fmt_percentual(disp_info["cobertura"])
        provisorio_texto = " · provisória" if disp_info["provisorio"] else ""
        momento = (
            fmt_momento_br(medicao["coletado_em"])
            if medicao.get("coletado_em")
            else "sem medição registrada"
        )
        dominio = urlparse(servico.url).netloc
        cards.append(
            '<div class="premium-servico-card">'
            '<div class="premium-servico-info">'
            f'<a class="premium-servico-nome" href="{escape(servico.url, quote=True)}" '
            f'target="_blank" rel="noopener">{escape(servico.nome)}</a>'
            f'<div class="premium-meta">{escape(servico.categoria)} · '
            f'{escape(servico.descricao)} · {escape(dominio)}</div>'
            "</div>"
            '<div class="premium-servico-leitura">'
            + _badge_html(medicao.get("status"))
            + f'<span>latência {escape(fmt_latencia(medicao.get("latencia_ms")))}</span>'
            + f'<span>disponibilidade temporal 30 dias {escape(disp_texto)} '
            + f'· cobertura {escape(cobertura_texto)}{escape(provisorio_texto)}</span>'
            + f'<span>{escape(momento)}</span>'
            + "</div></div>"
        )
    if cards:
        st.markdown(
            '<div class="premium-pagina">' + "".join(cards) + "</div>",
            unsafe_allow_html=True,
        )

    st.markdown(
        '<div class="premium-pagina"><div class="premium-secao">'
        "Incidentes confirmados</div></div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="premium-pagina">' + incidentes_html(medicoes) + "</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="premium-pagina"><div class="premium-rodape">'
        "<strong>Caiu Aí? — NOC público da internet brasileira.</strong> "
        "Medição técnica de endpoints públicos; homepage responder não prova "
        "que app, Pix, login ou transação funciona. Bloqueio anti-bot, "
        "inclusive desafio com HTTP 200, não é queda confirmada. Falha "
        "ambígua do coletor é desconhecido. Não é alerta oficial."
        "</div></div>",
        unsafe_allow_html=True,
    )
