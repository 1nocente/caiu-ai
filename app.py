"""Caiu Aí? — o NOC público da internet brasileira (dashboard Streamlit)."""
from __future__ import annotations

import os
import sys
from html import escape
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from caiu_ai.analise import (avaliar_degradacao, correlacao_simultanea,  # noqa: E402
                             disponibilidade, disponibilidade_temporal,
                             ranking)
from caiu_ai.catalogo import CATEGORIAS, POR_ID, SERVICOS  # noqa: E402
from caiu_ai.dados import carregar_com_diagnostico, ultima_por_servico  # noqa: E402
from caiu_ai.apresentacao import (fmt_latencia,  # noqa: E402
                                  fmt_momento_br, fmt_percentual,
                                  segundos_para_atualizar)
from caiu_ai.incidentes import detectar_incidentes  # noqa: E402
from caiu_ai.probe import sondar_todos  # noqa: E402

st.set_page_config(page_title="Caiu Aí? — NOC da internet brasileira",
                   page_icon="📡", layout="wide")

CSS = (Path(__file__).resolve().parent / "assets" / "dashboard.css").read_text(encoding="utf-8")
st.markdown(CSS, unsafe_allow_html=True)

SELOS = {
    "operacional": ("OPERACIONAL", "op"),
    "degradado": ("DEGRADADO", "deg"),
    "fora_do_ar": ("FORA DO AR", "fora"),
    "bloqueado": ("BLOQUEADO", "bloq"),
    "desconhecido": ("DESCONHECIDO", "bloq"),
}
NOMES = {s.id: s.nome for s in SERVICOS}
CATS = {s.id: s.categoria for s in SERVICOS}


def selo(status: str) -> str:
    texto, classe = SELOS.get(status, SELOS["desconhecido"])
    return f'<span class="selo {classe}">{texto}</span>'


def fmt_lat(valor) -> str:
    return fmt_latencia(None if valor is None or pd.isna(valor) else valor)


def card_servico(servico, medicao: dict, *, detalhe: bool = False) -> str:
    """Uma única apresentação para o wallboard e os resultados da busca."""
    status = medicao.get("status", "desconhecido")
    if status not in SELOS:
        status = "desconhecido"
    nome = escape(servico.nome)
    letras = [c for c in servico.nome if c.isalnum()]
    iniciais = escape("".join(letras[:2]).upper())
    dominio = urlparse(servico.url).netloc
    logo = (f'<img class="service-logo" alt="" loading="lazy" '
            f'src="https://www.google.com/s2/favicons?domain={dominio}&sz=64" '
            f'onerror="this.remove()">')
    motivo = escape(str(medicao.get("motivo", "sem medição")))
    extra = ""
    if detalhe:
        momento = fmt_momento_br(medicao["coletado_em"]) if medicao else "—"
        extra = (f'<div class="meta">{escape(servico.categoria)} · última coleta '
                 f'{escape(momento)}</div>')
    return (
        f'<div class="card st-{status}">'
        f'<div class="service-head"><span class="service-icon" aria-hidden="true">'
        f'{iniciais}{logo}</span><span class="nome">{nome}</span></div>'
        f'{selo(status)}'
        f'<div class="service-reading"><span class="rotulo">Latência</span>'
        f'<span class="lat">{fmt_lat(medicao.get("latencia_ms"))}</span></div>'
        f'<div class="meta">{motivo}</div>{extra}</div>'
    )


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


@st.cache_data(ttl=300, show_spinner=False)
def verificar_ao_vivo() -> list[dict]:
    """Sondagem ao vivo compartilhada: no máximo uma a cada 5 minutos.

    Todos os visitantes veem o mesmo retrato dentro da janela, então abrir
    o painel não vira uma rajada de requisições contra os serviços.
    """
    # Timeout ao vivo separado: 2 s para conectar + 4 s para ler.
    return [m.para_dict() for m in sondar_todos(
        SERVICOS, timeout_s=(2, 4), concorrencia=6)]


medicoes, usando_exemplo, diagnostico_carga = carregar_com_diagnostico()
ultimas = ultima_por_servico(medicoes)
df = pd.DataFrame(medicoes)

st.sidebar.markdown(
    '<div class="brand"><span class="brand-mark" aria-hidden="true">↗</span>'
    '<div><div class="brand-name">Caiu Aí?</div>'
    '<div class="brand-subtitle">Observatório da internet</div></div></div>'
    '<div class="nav-label">Painel de monitoramento</div>', unsafe_allow_html=True)
pagina = st.sidebar.radio(
    "Página",
    ["Visão geral (wallboard)", "Serviços", "Incidentes",
     "Ranking de confiabilidade", "Visualização premium",
     "Metodologia e fontes"],
    label_visibility="collapsed")
st.sidebar.markdown("---")
st.sidebar.markdown(
    '<div class="sidebar-note"><strong>Transparência em primeiro lugar</strong>'
    'Medição de endpoints públicos. Uma homepage responder não prova que o '
    'app, o Pix ou uma transação funciona. Não é alerta oficial.</div>'
    '<div class="sidebar-foot">Dados abertos · Código aberto · Brasil</div>',
    unsafe_allow_html=True)
st.sidebar.link_button("Ver projeto no GitHub ↗", "https://github.com/1nocente/caiu-ai")

st.markdown(
    '<div class="hero"><div class="hero-top">'
    '<span class="marca">NOC público · Brasil</span>'
    '<span class="hero-tag">Ao vivo ao abrir · histórico da coleta agendada</span></div>'
    '<h1>A internet brasileira, em um só painel.</h1>'
    '<p><span class="pergunta">O Pix caiu ou é a sua internet?</span> '
    'Acompanhe os serviços essenciais do Brasil com medições técnicas, '
    'histórico e transparência — sem depender de reclamações.</p></div>',
    unsafe_allow_html=True)
if usando_exemplo:
    st.warning("⚠️ **Modo exemplo:** ainda não há uma coleta real completa "
               "e confiável dos 30 serviços num mesmo lote; os números "
               "abaixo são sintéticos e rotulados, só para demonstrar o "
               "painel. Rode `python scripts/coletar.py` para a primeira "
               "coleta real completa.")
for aviso in diagnostico_carga.get("avisos", []):
    st.warning(f"⚠️ **Integridade dos dados:** {aviso}")
if pagina == "Visão geral (wallboard)":
    fonte_status = "status da última coleta registrada"
    if not usando_exemplo and os.getenv("CAIU_AI_AO_VIVO", "1") != "0":
        coluna_botao, coluna_nota = st.columns([1, 3])
        if coluna_botao.button("↻ Verificar agora"):
            restante = segundos_para_atualizar(
                st.session_state.get("ultima_atualizacao_manual"))
            if restante:
                st.session_state["aviso_cooldown"] = (
                    f"Aguarde {restante}s para forçar outra verificação; "
                    "o retrato compartilhado continua válido.")
            else:
                st.session_state["ultima_atualizacao_manual"] = datetime.now(
                    timezone.utc)
                st.session_state.pop("aviso_cooldown", None)
                verificar_ao_vivo.clear()
        coluna_nota.caption(
            "Ao abrir, o painel sonda os 30 serviços na hora, com "
            "concorrência máxima de 6. O retrato é compartilhado por "
            "5 minutos entre visitantes para não pesar nos serviços; "
            "o histórico continua vindo da coleta agendada, nominalmente "
            "a cada 30 minutos e sujeita a atrasos/lacunas.")
        if st.session_state.get("aviso_cooldown"):
            st.info(st.session_state["aviso_cooldown"])
        with st.spinner("Sondando os 30 serviços agora…"):
            retrato = verificar_ao_vivo()
        if retrato:
            ultimas = {m["servico_id"]: m for m in retrato}
            momento = max(m["coletado_em"] for m in retrato)
            fonte_status = "status da verificação ao vivo"
            st.success(f"**AO VIVO** · verificado {fmt_momento_br(momento)} "
                       "a partir do servidor do painel")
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
            st.markdown(card_servico(servico, m, detalhe=True), unsafe_allow_html=True)
    st.markdown(
        '<div class="section-heading"><h2>Serviços por categoria</h2>'
        f'<span>{len(SERVICOS)} serviços monitorados · {fonte_status}</span></div>',
        unsafe_allow_html=True)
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
            cards.append(card_servico(servico, m))
        st.markdown('<div class="grade">' + "".join(cards) + "</div>",
                    unsafe_allow_html=True)
    grupos = correlacao_simultanea(medicoes, CATS)
    if grupos:
        st.markdown("### Degradações simultâneas no histórico "
                    "(hipótese de causa comum)")
        for g in grupos[-5:]:
            nomes = ", ".join(NOMES.get(s, s) for s in g["servicos_afetados"])
            st.markdown(f'<div class="card"><b>{fmt_momento_br(g["coletado_em"])}</b> — '
                        f'{nomes}<br><small>{g["leitura"]}</small></div>',
                        unsafe_allow_html=True)

elif pagina == "Serviços":
    escolhido = st.selectbox("Serviço", [s.id for s in SERVICOS],
                             format_func=lambda sid: NOMES[sid])
    servico = POR_ID[escolhido]
    st.markdown(f"### {servico.nome} · {servico.categoria}")
    st.caption(f"{servico.descricao} · endpoint sondado: `{servico.url}`")
    serie = [m for m in medicoes if m["servico_id"] == escolhido]
    disp = disponibilidade_temporal(serie)
    disp_amostras = disponibilidade(serie)
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Disponibilidade temporal (30 dias)",
              fmt_percentual(disp["disponibilidade"], 2))
    c2.metric("Cobertura da janela", fmt_percentual(disp["cobertura"], 2))
    c3.metric("SLO alvo", fmt_percentual(disp.get("slo_alvo", 0.99), 0))
    c4.metric("Error budget temporal restante",
              fmt_percentual(disp["error_budget_restante"], 0))
    c5.metric("Medições inconclusivas", disp["inconclusivas"])
    st.caption(
        "Leitura temporal ponderada só pelo tempo observado até a última "
        f"coleta registrada; teto de {disp['teto_cobertura_min']:.0f} min "
        "por medição conclusiva. Gaps e bloqueado/desconhecido são tempo "
        f"não observado. Status: {disp['rotulo_confianca']}. "
        "Disponibilidade secundária por amostras conclusivas: "
        f"{fmt_percentual(disp_amostras['disponibilidade'], 2)}.")
    historico = [m["latencia_ms"] for m in serie[:-1]
                 if m["status"] in ("operacional", "degradado")
                 and m.get("latencia_ms") is not None]
    if serie:
        ultima = serie[-1]
        if ultima["status"] in ("operacional", "degradado"):
            avaliacao = avaliar_degradacao(ultima.get("latencia_ms"), historico)
            detalhe = avaliacao["motivo"]
        else:
            detalhe = ultima.get("motivo", "sem detalhe")
        st.markdown(f"**Última leitura:** {selo(ultima['status'])} "
                    f"{fmt_lat(ultima.get('latencia_ms'))} — "
                    f"{detalhe}", unsafe_allow_html=True)
    if serie:
        st.markdown("**Últimas medições** (verde operacional · amarelo "
                    "degradado · vermelho fora do ar · cinza bloqueado/"
                    "desconhecido)")
        st.markdown(faixa_disponibilidade(serie), unsafe_allow_html=True)
        if disp["provisorio"]:
            st.info("Cobertura temporal ainda insuficiente para veredito "
                    "de SLO: o percentual descreve só o tempo observado "
                    "e deve ser lido como provisório.")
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
                              paper_bgcolor="#111923", plot_bgcolor="#111923",
                              font=dict(family="Arial, sans-serif", color="#a0afc0"),
                              margin=dict(l=20, r=20, t=60, b=30),
                              hovermode="x unified")
            fig.update_traces(line_color="#51e0ae", line_width=2,
                              marker=dict(size=6, color="#51e0ae"))
            fig.update_xaxes(showgrid=False)
            fig.update_yaxes(gridcolor="#283544")
            fig.update_yaxes(rangemode="tozero")
            st.plotly_chart(fig, width="stretch")
        elif not sub.empty:
            st.caption("Gráfico de latência aparece a partir de 4 medições; "
                       "com menos pontos ele sugeriria tendência que não existe.")

elif pagina == "Incidentes":
    incidentes = detectar_incidentes(medicoes)
    st.markdown("### Incidentes detectados")
    st.caption("Incidente = 2 medições conclusivas fora do ar sem uma "
               "resposta válida entre elas. Bloqueado/desconhecido não "
               "abre, não fecha e não reseta a sequência.")
    if not incidentes:
        st.success("Nenhum incidente no histórico carregado.")
    for inc in incidentes[:50]:
        sem_recuperacao = inc.get("sem_recuperacao_confirmada")
        fim = (fmt_momento_br(inc["fim"]) if inc["fim"]
               else "sem recuperação confirmada" if sem_recuperacao
               else "em andamento")
        estado = ("ABERTO — SEM RECUPERAÇÃO CONFIRMADA"
                  if sem_recuperacao else inc["status"].upper())
        st.markdown(
            f'<div class="card"><b>{NOMES.get(inc["servico_id"], inc["servico_id"])}</b> '
            f'{selo("fora_do_ar" if inc["status"] == "aberto" else "operacional")} '
            f'<b>{estado}</b><br>'
            f'Início: {fmt_momento_br(inc["inicio"])} · Fim: {fim} · '
            f'{inc["medicoes_fora"]} medições fora do ar · '
            f'última evidência conclusiva: '
            f'{fmt_momento_br(inc["ultima_evidencia_conclusiva"])} · '
            f'{inc.get("medicoes_inconclusivas_apos_abertura", 0)} '
            f'inconclusiva(s) após a abertura<br>'
            f'<small>{inc["motivo"]}</small></div>', unsafe_allow_html=True)

elif pagina == "Ranking de confiabilidade":
    st.markdown("### Quem ficou mais tempo no ar?")
    st.caption("Ranking pela disponibilidade temporal de 30 dias até a "
               "última coleta registrada, ponderada só pelo tempo "
               "observado. Bloqueado/desconhecido e gaps reduzem a "
               "cobertura; não viram sucesso nem queda.")
    linhas = ranking(medicoes, NOMES)
    if linhas and any(l["provisorio"] for l in linhas):
        st.info("Há serviços com cobertura temporal insuficiente: a "
                "posição deles é provisória e não é veredito de SLO. "
                "Empates usam cobertura e latência mediana.")
    tabela = pd.DataFrame([{
        "Serviço": l["nome"],
        "Categoria": CATS.get(l["servico_id"], ""),
        "Disponibilidade temporal (30 dias)": fmt_percentual(
            l["disponibilidade"], 2),
        "Cobertura": fmt_percentual(l["cobertura"], 2),
        "Leitura": l["rotulo_confianca"],
        "Disponibilidade por amostras": fmt_percentual(
            l["disponibilidade_amostras"], 2),
        "Latência mediana": fmt_lat(l["latencia_mediana_ms"]),
        "Error budget temporal restante": fmt_percentual(
            l["error_budget_restante"], 0),
        "Medições conclusivas na janela": l["amostras_validas"],
        "Inconclusivas na janela": l["inconclusivas"],
        "Medições": l["total_medicoes"],
    } for l in linhas])
    st.dataframe(tabela, width="stretch", hide_index=True)

elif pagina == "Visualização premium":
    # Import preguiçoso: a página premium é um módulo novo e opcional na
    # navegação. Se ele tiver algum problema, as demais páginas continuam
    # importáveis; também evita prender o carregamento inicial a esse CSS.
    from caiu_ai.premium import render_premium

    render_premium(medicoes, usando_exemplo, ultimas)

else:  # Metodologia e fontes
    st.markdown("### Como cada número é produzido")
    st.markdown("""
- **Sondagem leve:** 1 requisição GET por serviço por coleta
  agendada nominalmente a cada 30 min via GitHub Actions (pode
  atrasar ou pular janela), User-Agent identificável, timeout HTTP
  separado de 4 s para conectar + 8 s para ler, sem login e sem
  baixar o corpo da página.
- **Classificação:** operacional / degradado / fora do ar /
  **bloqueado** (HTTP 401/403/429 ou desafio anti-bot servido com
  HTTP 200 — *não* é queda confirmada e nunca é contornado) /
  desconhecido. Erro ambíguo de DNS, TLS, proxy ou conexão
  interrompida a partir do coletor também é desconhecido.
- **Degradação:** o status gravado usa limiar absoluto de 4 s ou TLS
  expirado. A comparação com o próprio histórico (mediana + MAD,
  z robusto > 3,5, com pisos de variação) é diagnóstico na página
  Serviços e não reclassifica sozinha a medição.
- **Incidente:** 2 medições conclusivas fora do ar sem resposta
  válida entre elas; bloqueado/desconhecido não abre, não fecha e
  não reseta a sequência. Aberto sem resposta válida posterior é
  “sem recuperação confirmada”, nunca fechado automaticamente.
- **Disponibilidade/SLO temporal:** janela deslizante de 30 dias até
  a última coleta registrada, alvo de 99% do tempo observado. Cada
  medição conclusiva cobre até a próxima medição, com teto de
  45 minutos; gaps e bloqueado/desconhecido viram tempo não
  observado e reduzem a cobertura. Cobertura abaixo de 80% é leitura
  provisória, sem veredito de SLO. A disponibilidade por amostras é
  secundária e rotulada.
- **Integridade:** linhas JSONL inválidas são ignoradas e contadas;
  o SHA-256 do manifesto é validado na carga e divergência é avisada,
  sem tratar o histórico real como confiável.
- **Correlação:** degradações no mesmo lote de coleta são *hipótese*
  de causa comum, nunca conclusão; provedor de nuvem/CDN não é
  afirmado sem evidência.
- **Logos:** os ícones ao lado dos nomes são os favicons públicos de\n  cada serviço, usados só para identificação visual. As marcas\n  pertencem aos respectivos donos; não há afiliação nem endosso.\n  Se um favicon não carregar, o card mostra as iniciais do serviço.\n- **Ao vivo ao abrir:** a Visão geral sonda os 30 serviços quando o\n  painel abre, com concorrência máxima de 6, retrato\n  compartilhado por 5 minutos entre visitantes e cooldown de\n  60 segundos no botão manual. É uma leitura do servidor do painel, fora do Brasil;\n  o histórico, incidentes e ranking continuam vindo da coleta\n  agendada, nominalmente a cada 30 minutos e sujeita a lacunas.\n- **Limite central:** homepage responder **não** prova que o app, o
  Pix ou uma transação funciona. É um sinal técnico público, não um
  alerta oficial nem um teste de ponta a ponta.
""")
    st.markdown("### Serviços e endpoints sondados")
    st.dataframe(pd.DataFrame([{
        "Serviço": s.nome, "Categoria": s.categoria, "Endpoint": s.url,
        "Descrição": s.descricao} for s in SERVICOS]),
        width="stretch", hide_index=True)


st.markdown(
    '<div class="footer"><span>Caiu Aí? · O NOC público da internet brasileira</span>'
    '<span>Bloqueio não é queda. Medição não é alerta oficial.</span></div>',
    unsafe_allow_html=True)
