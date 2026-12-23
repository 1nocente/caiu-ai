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
from caiu_ai.apresentacao import (avaliar_frescor, fmt_latencia,  # noqa: E402
                                  fmt_momento_br, fmt_percentual)
from caiu_ai.incidentes import detectar_incidentes  # noqa: E402

st.set_page_config(page_title="Caiu Aí? — NOC da internet brasileira",
                   page_icon="📡", layout="wide")

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800;900&family=JetBrains+Mono:wght@500;700&display=swap');
:root { --fundo:#050d1a; --painel:#0b1a2e; --painel2:#0f233d; --borda:#1c3555;
        --texto:#eaf2fb; --muted:#93aed0; --verde:#2ee59d; --amarelo:#ffb020;
        --vermelho:#ff4d5e; --azul:#4da3ff; }
.stApp { background:
  radial-gradient(1100px 500px at 85% -10%, rgba(46,229,157,.14), transparent 60%),
  radial-gradient(900px 480px at -10% 0%, rgba(77,163,255,.16), transparent 55%),
  var(--fundo); color:var(--texto); font-family:'Inter',system-ui,sans-serif; }
.block-container { max-width:1440px; padding-top:1.2rem; }
section[data-testid="stSidebar"] { background:linear-gradient(180deg,#081426,#050d1a);
  border-right:1px solid var(--borda); }
section[data-testid="stSidebar"] * { font-family:'Inter',system-ui,sans-serif; }
[data-testid="stHeader"] { background:transparent; }
.hero { background:linear-gradient(120deg, rgba(11,26,46,.92), rgba(15,35,61,.75));
  border:1px solid var(--borda); border-radius:22px; padding:26px 30px 22px;
  margin-bottom:16px; box-shadow:0 18px 50px rgba(0,0,0,.35); }
.hero .marca { font-family:'JetBrains Mono',monospace; color:var(--verde);
  letter-spacing:.22em; font-size:.78rem; font-weight:700; }
.hero h1 { font-size:3rem; font-weight:900; margin:.15rem 0 .3rem; letter-spacing:-.02em; }
.hero p { color:var(--muted); font-size:1.05rem; margin:0; max-width:820px; }
.hero .pergunta { color:var(--texto); font-weight:800; }
.card { background:linear-gradient(160deg,var(--painel2),var(--painel));
  border:1px solid var(--borda); border-radius:16px; padding:16px 18px;
  margin-bottom:12px; min-height:126px; position:relative; overflow:hidden;
  transition:transform .15s ease, border-color .15s ease; }
.card:hover { transform:translateY(-2px); border-color:#2c4f7c; }
.card::before { content:""; position:absolute; left:0; top:0; bottom:0; width:4px;
  background:var(--azul); }
.card.st-operacional::before { background:var(--verde); }
.card.st-degradado::before { background:var(--amarelo); }
.card.st-fora_do_ar::before { background:var(--vermelho); }
.card.st-bloqueado::before, .card.st-desconhecido::before { background:#42597a; }
.card .nome { font-weight:800; font-size:1.02rem; }
.card .meta { color:var(--muted); font-size:.85rem; }
.card .lat { font-family:'JetBrains Mono',monospace; font-weight:700; }
.kpi-card { text-align:left; min-height:104px; }
.kpi { font-size:2.5rem; font-weight:900; line-height:1.05; }
.rotulo { color:var(--muted); font-size:.78rem; text-transform:uppercase;
          letter-spacing:.09em; font-weight:700; }
.selo { display:inline-block; padding:3px 11px; border-radius:999px;
        font-size:.74rem; font-weight:800; letter-spacing:.04em; margin:6px 0; }
.op { background:rgba(46,229,157,.15); color:var(--verde); }
.deg { background:rgba(255,176,32,.15); color:var(--amarelo); }
.fora { background:rgba(255,77,94,.16); color:var(--vermelho); }
.bloq { background:rgba(147,174,208,.14); color:#a9c2e2; }
.grade { display:grid; grid-template-columns:repeat(auto-fill,minmax(250px,1fr));
         gap:12px; margin-bottom:8px; }
.grade .card { margin-bottom:0; height:100%; }
.categoria { display:flex; align-items:baseline; gap:12px; margin:22px 0 10px; }
.categoria h3 { margin:0; font-size:1.25rem; font-weight:800; }
.categoria .resumo { color:var(--muted); font-size:.88rem;
  font-family:'JetBrains Mono',monospace; }
.faixa { display:flex; gap:2px; margin:8px 0; flex-wrap:wrap; }
.bloco { width:10px; height:22px; border-radius:2px; }
.b-op{background:#2ee59d}.b-deg{background:#ffb020}.b-fora{background:#ff4d5e}
.b-bloq{background:#3a4a66}.b-desconhecido{background:#5a6a82}
h1,h2,h3 { color:#f2f7fd; }
div[data-testid="stTextInput"] input { background:var(--painel);
  border:1px solid var(--borda); border-radius:14px; color:var(--texto);
  padding:.85rem 1rem; font-size:1.02rem; }
div[data-testid="stTextInput"] input:focus { border-color:var(--verde);
  box-shadow:0 0 0 3px rgba(46,229,157,.18); }
div[data-testid="stMetric"] { background:linear-gradient(160deg,var(--painel2),var(--painel));
  border:1px solid var(--borda); border-radius:16px; padding:14px 16px; }
@media (max-width:640px) {
  .hero { padding:20px; } .hero h1 { font-size:2.1rem; }
  .grade { grid-template-columns:1fr; }
}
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
    return fmt_latencia(None if valor is None or pd.isna(valor) else valor)


def faixa_disponibilidade(serie: list[dict], limite: int = 48) -> str:
    """Faixa visual das últimas medições (uma barrinha por coleta)."""
    blocos = []
    for m in serie[-limite:]:
        classe = {"operacional": "b-op", "degradado": "b-deg",
                  "fora_do_ar": "b-fora", "bloqueado": "b-bloq"}.get(
                      m["status"], "b-desconhecido")
        blocos.append(f'<span class="bloco {classe}" '
                      f'title="{fmt_momento_br(m["coletado_em"])} · '
                      f'{m["status"]}"></span>')
    return '<div class="faixa">' + "".join(blocos) + "</div>"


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

st.markdown(
    '<div class="hero"><div class="marca">NOC PÚBLICO · BRASIL</div>'
    '<h1>📡 Caiu Aí?</h1>'
    '<p><span class="pergunta">O Pix caiu ou é a sua internet?</span> '
    'Este painel sonda os serviços essenciais do Brasil e mostra o que a '
    'medição técnica diz — sem depender de reclamação.</p></div>',
    unsafe_allow_html=True)
if usando_exemplo:
    st.warning("⚠️ **Modo exemplo:** ainda não há coleta real suficiente; "
               "os números abaixo são sintéticos e rotulados, só para "
               "demonstrar o painel. Rode `python scripts/coletar.py` "
               "para a primeira coleta real.")
elif medicoes:
    ultima = max(m["coletado_em"] for m in medicoes)
    frescor = avaliar_frescor(ultima)
    texto = (f"**{frescor['rotulo']}** · última coleta "
             f"{fmt_momento_br(ultima)} (há {frescor['idade_min']} min) · "
             f"{len(medicoes)} medições no histórico · coleta a cada 30 min")
    if frescor["nivel"] == "fresco":
        st.success(texto)
    elif frescor["nivel"] == "atrasado":
        st.warning(texto + " — o cron do GitHub pode atrasar; o painel "
                           "mostra a última medição real, sem inventar dado.")
    else:
        st.error(texto + " — verifique o workflow de coleta no GitHub.")

if pagina == "Visão geral (wallboard)":
    contagem = {s: 0 for s in SELOS}
    for m in ultimas.values():
        contagem[m["status"]] = contagem.get(m["status"], 0) + 1
    cols = st.columns(5)
    for col, (status, rotulo) in zip(cols, [
            ("operacional", "Operacionais"), ("degradado", "Degradados"),
            ("fora_do_ar", "Fora do ar"), ("bloqueado", "Bloqueados"),
            ("desconhecido", "Desconhecidos")]):
        col.markdown(f'<div class="card kpi-card st-{status}">'
                     f'<div class="rotulo">{rotulo}</div>'
                     f'<div class="kpi">{contagem.get(status, 0)}</div></div>',
                     unsafe_allow_html=True)
    busca = st.text_input(
        "🔎 Caiu aí? Busque um serviço",
        placeholder="Ex.: Pix, gov.br, Netflix, Nubank…").strip().lower()
    if busca:
        achados = [s for s in SERVICOS
                   if busca in s.nome.lower() or busca in s.id
                   or busca in s.categoria.lower()
                   or (busca == "pix" and "pix" in s.nome.lower())]
        if not achados:
            st.info("Nenhum serviço monitorado com esse nome ainda.")
        for servico in achados:
            m = ultimas.get(servico.id, {})
            st.markdown(
                f'<div class="card st-{m.get("status", "desconhecido")}"><span class="nome">{servico.nome}</span> · {servico.categoria}<br>'
                f'{selo(m.get("status", "desconhecido"))} '
                f'latência {fmt_lat(m.get("latencia_ms"))}<br>'
                f'<small>{m.get("motivo", "sem medição")} · última coleta '
                f'{fmt_momento_br(m["coletado_em"]) if m else "—"}</small></div>',
                unsafe_allow_html=True)
    st.markdown("### Wallboard por categoria")
    for categoria in CATEGORIAS:
        servicos = [s for s in SERVICOS if s.categoria == categoria]
        ok = sum(1 for s in servicos
                 if ultimas.get(s.id, {}).get("status") == "operacional")
        st.markdown(
            f'<div class="categoria"><h3>{categoria}</h3>'
            f'<span class="resumo">{ok}/{len(servicos)} operacionais</span></div>',
            unsafe_allow_html=True)
        cards = []
        for servico in servicos:
            m = ultimas.get(servico.id, {})
            status = m.get("status", "desconhecido")
            cards.append(
                f'<div class="card st-{status}">'
                f'<div class="nome">{servico.nome}</div>'
                f'{selo(status)}<br>'
                f'<span class="rotulo">latência</span> '
                f'<span class="lat">{fmt_lat(m.get("latencia_ms"))}</span><br>'
                f'<span class="meta">{m.get("motivo", "sem medição")}</span></div>')
        st.markdown('<div class="grade">' + "".join(cards) + "</div>",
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
    c1.metric("Disponibilidade", fmt_percentual(disp["disponibilidade"], 2))
    c2.metric("SLO alvo", fmt_percentual(disp.get("slo_alvo", 0.99), 0))
    c3.metric("Error budget restante",
              fmt_percentual(disp["error_budget_restante"], 0))
    c4.metric("Medições inconclusivas", disp["inconclusivas"])
    historico = [m["latencia_ms"] for m in serie[:-1]
                 if m.get("latencia_ms") is not None]
    if serie:
        avaliacao = avaliar_degradacao(serie[-1].get("latencia_ms"), historico)
        st.markdown(f"**Última leitura:** {selo(serie[-1]['status'])} "
                    f"{fmt_lat(serie[-1].get('latencia_ms'))} — "
                    f"{avaliacao['motivo']}", unsafe_allow_html=True)
    if serie:
        st.markdown("**Últimas medições** (verde operacional · amarelo "
                    "degradado · vermelho fora do ar · cinza bloqueado/"
                    "desconhecido)")
        st.markdown(faixa_disponibilidade(serie), unsafe_allow_html=True)
        if disp["amostras_validas"] < 48:
            st.info("Histórico ainda curto (menos de 24 h de coletas "
                    "válidas): disponibilidade e ranking são leitura "
                    "inicial, não veredito.")
    if not df.empty:
        sub = df[(df.servico_id == escolhido) & df.latencia_ms.notna()].copy()
        if len(sub) >= 4:
            sub["coletado_em"] = (pd.to_datetime(sub["coletado_em"], utc=True)
                                  .dt.tz_convert("America/Sao_Paulo")
                                  .dt.tz_localize(None))
            fig = px.line(sub, x="coletado_em", y="latencia_ms", markers=True,
                          title=f"Latência — {servico.nome} (horário de Brasília)",
                          labels={"coletado_em": "coleta (Brasília)",
                                  "latencia_ms": "latência (ms)"})
            fig.update_layout(template="plotly_dark",
                              paper_bgcolor="#0f1e33", plot_bgcolor="#0f1e33")
            fig.update_yaxes(rangemode="tozero")
            st.plotly_chart(fig, width="stretch")
        elif not sub.empty:
            st.caption("Gráfico de latência aparece a partir de 4 medições; "
                       "com menos pontos ele sugeriria tendência que não existe.")

elif pagina == "Incidentes":
    incidentes = detectar_incidentes(medicoes)
    st.markdown("### Incidentes detectados")
    st.caption("Incidente = 2+ medições consecutivas fora do ar. "
               "Bloqueado/desconhecido não abre nem fecha incidente.")
    if not incidentes:
        st.success("Nenhum incidente no histórico carregado.")
    for inc in incidentes[:50]:
        fim = fmt_momento_br(inc["fim"]) if inc["fim"] else "em andamento"
        st.markdown(
            f'<div class="card"><b>{NOMES.get(inc["servico_id"], inc["servico_id"])}</b> '
            f'{selo("fora_do_ar" if inc["status"] == "aberto" else "operacional")}<br>'
            f'Início: {fmt_momento_br(inc["inicio"])} · Fim: {fim} · '
            f'{inc["medicoes_fora"]} medições fora do ar<br>'
            f'<small>{inc["motivo"]}</small></div>', unsafe_allow_html=True)

elif pagina == "Ranking de confiabilidade":
    st.markdown("### Quem ficou mais tempo no ar?")
    st.caption("Disponibilidade exclui medições bloqueadas/desconhecidas "
               "do denominador — elas aparecem na coluna de inconclusivas.")
    linhas = ranking(medicoes, NOMES)
    if linhas and max(l["amostras_validas"] for l in linhas) < 48:
        st.info("Ranking inicial: ainda há menos de 24 h de coletas "
                "válidas por serviço. Empates em 100% são desempatados "
                "pela latência mediana; trate como leitura provisória.")
    tabela = pd.DataFrame([{
        "Serviço": l["nome"],
        "Categoria": CATS.get(l["servico_id"], ""),
        "Disponibilidade": fmt_percentual(l["disponibilidade"], 2),
        "Latência mediana": fmt_lat(l["latencia_mediana_ms"]),
        "Error budget restante": fmt_percentual(l["error_budget_restante"], 0),
        "Medições válidas": l["amostras_validas"],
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
