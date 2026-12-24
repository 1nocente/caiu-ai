"""Testes da página premium corrigida, sem sondagem real."""

from caiu_ai import premium


def medicao(
    servico_id,
    coletado_em,
    status="operacional",
    latencia_ms=100,
    coleta_id=None,
    motivo="ok",
):
    item = {
        "servico_id": servico_id,
        "coletado_em": coletado_em,
        "status": status,
        "latencia_ms": latencia_ms,
        "motivo": motivo,
    }
    if coleta_id is not None:
        item["coleta_id"] = coleta_id
    return item


def test_import_premium_e_import_correto_de_incidentes():
    assert premium.detectar_incidentes.__module__ == "caiu_ai.incidentes"
    assert callable(premium.render_premium)


def test_heatmap_agrupa_coleta_id_com_timestamps_diferentes_e_sem_nan():
    medicoes = [
        medicao("gov-br", "2026-12-24T15:00:01+00:00", coleta_id="lote-1"),
        medicao(
            "nubank",
            "2026-12-24T15:00:09+00:00",
            status="bloqueado",
            latencia_ms=9000,
            coleta_id="lote-1",
        ),
        medicao("gov-br", "2026-12-24T15:30:02+00:00", coleta_id="lote-2"),
        # Nubank ausente no segundo lote: célula None, sem crash de customdata.
    ]

    dados = premium.dados_heatmap(medicoes)
    figura = premium.figura_heatmap_status(medicoes)

    assert dados["coletas"] == ["24/12 12:00:01", "24/12 12:30:02"]
    indice_nubank = dados["servico_ids"].index("nubank")
    assert dados["valores"][indice_nubank] == [
        premium.CODIGOS_STATUS["bloqueado"],
        None,
    ]
    assert dados["textos"][indice_nubank] == [
        "BLOQUEADO",
        "SEM MEDIÇÃO NESTE LOTE",
    ]
    trace = figura.data[0]
    assert trace.zmin == -0.5
    assert trace.zmax == 4.5
    assert trace.customdata[indice_nubank][1] == "SEM MEDIÇÃO NESTE LOTE"


def test_heatmap_legado_agrupa_janela_curta_e_separa_lotes():
    medicoes = [
        medicao("gov-br", "2026-12-24T15:00:00+00:00"),
        medicao("nubank", "2026-12-24T15:00:45+00:00", status="desconhecido"),
        medicao("gov-br", "2026-12-24T15:30:00+00:00", status="degradado"),
    ]

    dados = premium.dados_heatmap(medicoes)

    assert dados["coletas"] == ["24/12 12:00:00", "24/12 12:30:00"]
    indice_nubank = dados["servico_ids"].index("nubank")
    assert dados["valores"][indice_nubank][0] == premium.CODIGOS_STATUS[
        "desconhecido"
    ]
    assert dados["valores"][indice_nubank][1] is None


def test_latencia_por_hora_exclui_bloqueado_desconhecido_e_fora():
    medicoes = [
        medicao("gov-br", "2026-12-24T15:05:00+00:00", latencia_ms=100),
        medicao(
            "nubank",
            "2026-12-24T15:10:00+00:00",
            status="degradado",
            latencia_ms=300,
        ),
        medicao(
            "itau",
            "2026-12-24T15:12:00+00:00",
            status="bloqueado",
            latencia_ms=9000,
        ),
        medicao(
            "vivo",
            "2026-12-24T15:13:00+00:00",
            status="desconhecido",
            latencia_ms=8000,
        ),
        medicao(
            "x",
            "2026-12-24T15:14:00+00:00",
            status="fora_do_ar",
            latencia_ms=7000,
        ),
    ]

    dados = premium.dados_latencia_por_hora(medicoes)
    figura = premium.figura_latencia_por_hora(medicoes)

    assert dados == [
        {
            "hora": dados[0]["hora"],
            "rotulo": "24/12 12:00",
            "latencia_mediana_ms": 200,
            "amostras": 2,
        }
    ]
    assert list(figura.data[0].y) == [200]


def test_ranking_html_sem_keyerror_e_none_nao_vira_zero():
    html = premium.ranking_html(
        [
            {
                "servico_id": "gov-br",
                "nome": "gov.br",
                "disponibilidade": 0.5,
                "error_budget_restante": 0.0,
                "latencia_mediana_ms": 123,
                "amostras_validas": 2,
                "inconclusivas": 1,
            },
            {
                "servico_id": "itau",
                "nome": "Itaú",
                "disponibilidade": None,
                "error_budget_restante": None,
                "latencia_mediana_ms": None,
                "amostras_validas": 0,
                "inconclusivas": 3,
            },
        ]
    )

    assert "50,00%" in html
    assert "premium-status-fora_do_ar" in html
    assert "sem dados" in html
    assert "error budget temporal: sem dados" in html
    assert "error budget temporal: 0,0%" in html


def test_disponibilidade_media_e_gauge_honestos_sem_dados():
    por_servico = {
        "gov-br": [
            medicao("gov-br", "2026-12-24T14:30:00+00:00"),
            medicao("gov-br", "2026-12-24T15:00:00+00:00"),
        ],
        "itau": [
            medicao(
                "itau",
                "2026-12-24T15:00:00+00:00",
                status="bloqueado",
                latencia_ms=9000,
            )
        ],
    }

    media, quantidade = premium.disponibilidade_media(por_servico)
    figura = premium.figura_disponibilidade_media(None)

    assert media == 1.0
    assert quantidade == 1
    assert "Disponibilidade temporal agregada (30 dias)" in figura.data[0].title.text
    assert "SLO global" not in figura.data[0].title.text
    assert figura.layout.annotations[0].text == "sem tempo conclusivo observado"


def test_css_premium_nao_altera_seletores_globais_nem_fonte_externa():
    css = premium.CSS_PREMIUM

    assert "html, body" not in css
    assert ".stApp" not in css
    assert "@import" not in css
    assert "fonts.googleapis" not in css
    assert ".premium-pagina" in css


def test_kpis_e_incidentes_com_status_inconclusivos():
    medicoes = [
        medicao("gov-br", "2026-12-24T15:00:00+00:00", status="fora_do_ar"),
        medicao("gov-br", "2026-12-24T15:30:00+00:00", status="fora_do_ar"),
        medicao("itau", "2026-12-24T15:30:00+00:00", status="bloqueado"),
    ]
    ultimas = {
        "gov-br": medicoes[1],
        "itau": medicoes[2],
        "vivo": medicao("vivo", "2026-12-24T15:30:00+00:00", status="desconhecido"),
    }

    kpis = premium.kpis_html(ultimas, None, 0)
    incidentes = premium.incidentes_html(medicoes)

    assert "Disponibilidade temporal" in kpis
    assert "sem dados" in kpis
    assert "Bloqueados" in kpis
    assert "Desconhecidos" in kpis
    assert "gov.br" in incidentes
    assert "ABERTO" in incidentes
