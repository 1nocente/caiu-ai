"""Caiu Aí? — o NOC público da internet brasileira (dashboard Streamlit)."""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from caiu_ai.analise import (avaliar_degradacao, correlacao_simultanea,  # noqa: E402
                             disponibilidade, ranking)
from caiu_ai.catalogo import CATEGORIAS, POR_ID, SERVICOS  # noqa: E402
from caiu_ai.dados import carregar, ultima_por_servico  # noqa: E402
from caiu_ai.incidentes import detectar_incidentes  # noqa: E402

st.set_page_config(page_title="Caiu Aí? — NOC da internet brasileira",
                   page_icon="📡", layout="wide")

CSS = """
<style>
.stApp { background: #07111f; color: #e6eef8; }
section[data-testid="stSidebar"] { background: #0b1a2e; }
.card { background:#0f1e33; border:1px solid #1d3350; border-radius:14px;
        padding:14px 16px; margin-bottom:10px; }
.kpi { font-size:2rem; font-weight:800; line-height:1.1; }
.rotulo { color:#8fb3d9; font-size:.82rem; text-transform:uppercase;
          letter-spacing:.06em; }
.selo { display:inline-block; padding:2px 10px; border-radius:999px;
        font-size:.78rem; font-weight:700; }
.op { background:#0d3b2a; color:#3ddc97; } .deg { background:#3d2f08; color:#ffb020; }
.fora { background:#3d1220; color:#ff4d5e; } .bloq { background:#26314a; color:#9db8dd; }
h1,h2,h3 { color:#f2f7fd; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

SELOS = {
    "operacional": ("🟢 OPERACIONAL", "op"),
    "degradado": ("🟡 DEGRADADO", "deg"),
    "fora_do_ar": ("🔴 FORA DO AR", "fora"),
    "bloqueado": ("🔒 BLOQUEADO", "bloq"),
    "desconhecido": ("⚪ DESCONHECIDO", "bloq"),
}
NOMES = {s.id: s.nome for s in SERVICOS}
CATS = {s.id: s.categoria for s in SERVICOS}


def selo(status: str) -> str:
    texto, classe = SELOS.get(status, SELOS["desconhecido"])
    return f'<span class="selo {classe}">{texto}</span>'


def fmt_lat(valor) -> str:
    return f"{valor:.0f} ms" if valor is not None and pd.notna(valor) else "—"


medicoes, usando_exemplo = carregar()
ultimas = ultima_por_servico(medicoes)
df = pd.DataFrame(medicoes)

st.sidebar.markdown("## 📡 Caiu Aí?")
st.sidebar.caption("O NOC público da internet brasileira")
pagina = st.sidebar.radio(
    "Página",
    ["Visão geral (wallboard)", "Serviços", "Incidentes",
     "Ranking de confiabilidade", "Metodologia e fontes"])
st.sidebar.markdown("---")
st.sidebar.caption(
    "Medição técnica de endpoints públicos. Homepage responder não "
    "prova que app, Pix ou transação funciona. Não é alerta oficial.")

st.title("📡 Caiu Aí?")
st.markdown("**O Pix caiu ou é a sua internet?** Este painel sonda, a cada "
            "coleta, os serviços essenciais do Brasil e mostra o que a "
            "medição técnica diz — sem depender de reclamação.")
if usando_exemplo:
    st.warning("⚠️ **Modo exemplo:** ainda não há coleta real suficiente; "
               "os números abaixo são sintéticos e rotulados, só para "
               "demonstrar o painel. Rode `python scripts/coletar.py` "
               "para a primeira coleta real.")
elif medicoes:
    ultima = max(m["coletado_em"] for m in medicoes)
    quando = datetime.fromisoformat(ultima)
    idade_min = (datetime.now(timezone.utc) - quando).total_seconds() / 60
    st.caption(f"Última coleta: {quando.strftime('%d/%m/%Y %H:%M')} UTC "
               f"(há {idade_min:.0f} min) · {len(medicoes)} medições no histórico")

if pagina == "Visão geral (wallboard)":
    contagem = {s: 0 for s in SELOS}
    for m in ultimas.values():
        contagem[m["status"]] = contagem.get(m["status"], 0) + 1
    cols = st.columns(5)
    for col, (status, rotulo) in zip(cols, [
            ("operacional", "Operacionais"), ("degradado", "Degradados"),
            ("fora_do_ar", "Fora do ar"), ("bloqueado", "Bloqueados"),
            ("desconhecido", "Desconhecidos")]):
        col.markdown(f'<div class="card"><div class="rotulo">{rotulo}</div>'
                     f'<div class="kpi">{contagem.get(status, 0)}</div></div>',
                     unsafe_allow_html=True)
    st.markdown("### Wallboard por categoria")
    for categoria in CATEGORIAS:
        st.markdown(f"#### {categoria}")
        servicos = [s for s in SERVICOS if s.categoria == categoria]
        cols = st.columns(min(4, len(servicos)))
        for i, servico in enumerate(servicos):
            m = ultimas.get(servico.id, {})
            cols[i % len(cols)].markdown(
                f'<div class="card"><b>{servico.nome}</b><br>'
                f'{selo(m.get("status", "desconhecido"))}<br>'
                f'<span class="rotulo">latência</span> '
                f'{fmt_lat(m.get("latencia_ms"))}<br>'
                f'<small>{m.get("motivo", "sem medição")}</small></div>',
                unsafe_allow_html=True)
    grupos = correlacao_simultanea(medicoes, CATS)
    if grupos:
        st.markdown("### Degradações simultâneas (hipótese de causa comum)")
        for g in grupos[-5:]:
            nomes = ", ".join(NOMES.get(s, s) for s in g["servicos_afetados"])
            st.markdown(f'<div class="card"><b>{g["coletado_em"]}</b> — '
                        f'{nomes}<br><small>{g["leitura"]}</small></div>',
                        unsafe_allow_html=True)

elif pagina == "Serviços":
    escolhido = st.selectbox("Serviço", [s.id for s in SERVICOS],
                             format_func=lambda sid: NOMES[sid])
    servico = POR_ID[escolhido]
    st.markdown(f"### {servico.nome} · {servico.categoria}")
    st.caption(f"{servico.descricao} · endpoint sondado: `{servico.url}`")
    serie = [m for m in medicoes if m["servico_id"] == escolhido]
    disp = disponibilidade(serie)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Disponibilidade", "—" if disp["disponibilidade"] is None
              else f"{disp['disponibilidade']:.2%}")
    c2.metric("SLO alvo", f"{disp['slo_alvo']:.0%}" if "slo_alvo" in disp else "99%")
    c3.metric("Error budget restante",
              "—" if disp["error_budget_restante"] is None
              else f"{disp['error_budget_restante']:.0%}")
    c4.metric("Medições inconclusivas", disp["inconclusivas"])
    historico = [m["latencia_ms"] for m in serie[:-1]
                 if m.get("latencia_ms") is not None]
    if serie:
        avaliacao = avaliar_degradacao(serie[-1].get("latencia_ms"), historico)
        st.markdown(f"**Última leitura:** {selo(serie[-1]['status'])} "
                    f"{fmt_lat(serie[-1].get('latencia_ms'))} — "
                    f"{avaliacao['motivo']}", unsafe_allow_html=True)
    if not df.empty:
        sub = df[(df.servico_id == escolhido) & df.latencia_ms.notna()].copy()
        if not sub.empty:
            sub["coletado_em"] = pd.to_datetime(sub["coletado_em"])
            fig = px.line(sub, x="coletado_em", y="latencia_ms",
                          title=f"Latência — {servico.nome}",
                          labels={"coletado_em": "coleta",
                                  "latencia_ms": "latência (ms)"})
            fig.update_layout(template="plotly_dark",
                              paper_bgcolor="#0f1e33", plot_bgcolor="#0f1e33")
            st.plotly_chart(fig, width="stretch")

elif pagina == "Incidentes":
    incidentes = detectar_incidentes(medicoes)
    st.markdown("### Incidentes detectados")
    st.caption("Incidente = 2+ medições consecutivas fora do ar. "
               "Bloqueado/desconhecido não abre nem fecha incidente.")
    if not incidentes:
        st.success("Nenhum incidente no histórico carregado.")
    for inc in incidentes[:50]:
        fim = inc["fim"] or "em andamento"
        st.markdown(
            f'<div class="card"><b>{NOMES.get(inc["servico_id"], inc["servico_id"])}</b> '
            f'{selo("fora_do_ar" if inc["status"] == "aberto" else "operacional")}<br>'
            f'Início: {inc["inicio"]} · Fim: {fim} · '
            f'{inc["medicoes_fora"]} medições fora do ar<br>'
            f'<small>{inc["motivo"]}</small></div>', unsafe_allow_html=True)

elif pagina == "Ranking de confiabilidade":
    st.markdown("### Quem ficou mais tempo no ar?")
    st.caption("Disponibilidade exclui medições bloqueadas/desconhecidas "
               "do denominador — elas aparecem na coluna de inconclusivas.")
    linhas = ranking(medicoes, NOMES)
    tabela = pd.DataFrame([{
        "Serviço": l["nome"],
        "Categoria": CATS.get(l["servico_id"], ""),
        "Disponibilidade": (None if l["disponibilidade"] is None
                            else round(l["disponibilidade"] * 100, 2)),
        "Latência mediana (ms)": l["latencia_mediana_ms"],
        "Error budget restante": (None if l["error_budget_restante"] is None
                                  else round(l["error_budget_restante"] * 100)),
        "Inconclusivas": l["inconclusivas"],
        "Medições": l["total_medicoes"],
    } for l in linhas])
    st.dataframe(tabela, width="stretch", hide_index=True)

else:  # Metodologia e fontes
    st.markdown("### Como cada número é produzido")
    st.markdown("""
- **Sondagem leve:** 1 requisição GET por serviço por coleta (a cada
  30 min via GitHub Actions), User-Agent identificável, timeout de
  12 s, sem login e sem baixar o corpo da página.
- **Classificação:** operacional / degradado / fora do ar /
  **bloqueado** (HTTP 401/403/429 — proteção anti-bot, *não* é queda
  confirmada e nunca é contornada) / desconhecido.
- **Degradação:** latência comparada ao próprio histórico do serviço
  (mediana + MAD, z robusto > 3,5), além de limiar absoluto de 4 s.
- **Incidente:** 2+ medições consecutivas fora do ar; fecha na
  primeira resposta válida.
- **Disponibilidade/SLO:** alvo de 99%; bloqueado/desconhecido sai do
  denominador e é reportado à parte.
- **Correlação:** degradações simultâneas são *hipótese* de causa
  comum, nunca conclusão; provedor de nuvem/CDN não é afirmado sem
  evidência.
- **Limite central:** homepage responder **não** prova que o app, o
  Pix ou uma transação funciona. É um sinal técnico público, não um
  alerta oficial nem um teste de ponta a ponta.
""")
    st.markdown("### Serviços e endpoints sondados")
    st.dataframe(pd.DataFrame([{
        "Serviço": s.nome, "Categoria": s.categoria, "Endpoint": s.url,
        "Descrição": s.descricao} for s in SERVICOS]),
        width="stretch", hide_index=True)
