from datetime import datetime, timezone

from caiu_ai.analise import (avaliar_degradacao, baseline,
                             correlacao_simultanea, disponibilidade,
                             disponibilidade_temporal,
                             disponibilidade_temporal_agregada, ranking)


def med(sid, status, lat=None, quando="2026-12-22T12:00:00+00:00",
        coleta_id=None):
    return {"servico_id": sid, "status": status, "latencia_ms": lat,
            "coletado_em": quando, "motivo": "", "coleta_id": coleta_id}


def test_baseline_exige_amostra_minima():
    assert baseline([100.0] * 5) is None
    base = baseline([100.0] * 10)
    assert base["mediana_ms"] == 100.0 and base["amostras"] == 10


def test_degradacao_contra_o_proprio_historico():
    historico = [300.0, 320.0, 290.0, 310.0, 305.0, 295.0, 315.0, 300.0,
                 308.0, 302.0]
    assert avaliar_degradacao(310.0, historico)["degradado"] is False
    resultado = avaliar_degradacao(3000.0, historico)
    assert resultado["degradado"] is True
    assert "mediana" in resultado["motivo"]


def test_sem_historico_sem_veredito():
    assert avaliar_degradacao(9000.0, [100.0])["degradado"] is False


def test_disponibilidade_exclui_inconclusivas():
    ms = [med("a", "operacional", 100)] * 9 + [med("a", "fora_do_ar")]
    ms += [med("a", "bloqueado", 50)] * 5 + [med("a", "desconhecido")]
    d = disponibilidade(ms)
    assert d["disponibilidade"] == 0.9
    assert d["inconclusivas"] == 6
    assert d["error_budget_restante"] == 0.0  # estourou o SLO de 99%
    assert d["dentro_do_slo"] is False


def test_disponibilidade_sem_amostra_valida():
    d = disponibilidade([med("a", "bloqueado", 50)])
    assert d["disponibilidade"] is None


def test_ranking_ordena_por_disponibilidade_e_latencia():
    horarios = [f"2026-12-22T{hora:02d}:00:00+00:00" for hora in range(10)]
    ms = ([med("rapido", "operacional", 100, h) for h in horarios]
          + [med("lento", "operacional", 900, h) for h in horarios]
          + [med("instavel", "operacional", 100, h) for h in horarios[:5]]
          + [med("instavel", "fora_do_ar", quando=h) for h in horarios[5:]])
    ordem = [l["servico_id"] for l in ranking(
        ms, {"rapido": "Rápido", "lento": "Lento", "instavel": "Instável"})]
    assert ordem == ["rapido", "lento", "instavel"]


def test_correlacao_simultanea_exige_tres_e_rotula_hipotese():
    quando = "2026-12-22T12:00:00+00:00"
    ms = [med(s, "fora_do_ar", quando=quando) for s in ("a", "b")]
    assert correlacao_simultanea(ms, {}) == []
    ms.append(med("c", "degradado", 5000, quando))
    grupos = correlacao_simultanea(ms, {"a": "Bancos", "b": "Bancos",
                                        "c": "Streaming"})
    assert len(grupos) == 1
    assert grupos[0]["por_categoria"] == {"Bancos": 2, "Streaming": 1}
    assert "hipótese" in grupos[0]["leitura"]


def test_mad_zero_nao_gera_degradacao_por_fracao_de_ms():
    historico = [100.0] * 10
    assert avaliar_degradacao(100.1, historico)["degradado"] is False
    assert avaliar_degradacao(149.0, historico)["degradado"] is False
    resultado = avaliar_degradacao(300.0, historico)
    assert resultado["degradado"] is True
    assert "inf" not in resultado["motivo"]


def test_ranking_ignora_latencia_de_bloqueio():
    ms = [med("a", "operacional", 500)] * 9
    ms += [med("a", "bloqueado", 10)] * 9
    (linha,) = ranking(ms, {"a": "A"})
    assert linha["latencia_mediana_ms"] == 500.0
    assert linha["inconclusivas"] == 9


def test_correlacao_legado_agrupa_mesmo_lote_em_segundos_distintos():
    ms = [
        med("a", "fora_do_ar", quando="2026-12-22T22:59:21+00:00"),
        med("b", "degradado", 5000, "2026-12-22T22:59:23+00:00"),
        med("c", "fora_do_ar", quando="2026-12-22T22:59:25+00:00"),
        med("d", "fora_do_ar", quando="2026-12-22T23:33:37+00:00"),
        med("e", "fora_do_ar", quando="2026-12-22T23:33:38+00:00"),
        med("f", "degradado", 5000, "2026-12-22T23:33:39+00:00"),
    ]
    grupos = correlacao_simultanea(ms, {})
    assert len(grupos) == 2
    assert grupos[0]["servicos_afetados"] == ["a", "b", "c"]
    assert grupos[1]["servicos_afetados"] == ["d", "e", "f"]


def test_correlacao_usa_coleta_id_e_nao_duplica_servico():
    ms = [
        med("a", "fora_do_ar", quando="2026-12-24T12:00:00+00:00",
            coleta_id="lote-1"),
        med("a", "fora_do_ar", quando="2026-12-24T12:00:30+00:00",
            coleta_id="lote-1"),
        med("b", "fora_do_ar", quando="2026-12-24T12:01:30+00:00",
            coleta_id="lote-1"),
        med("c", "degradado", 5000, "2026-12-24T12:02:30+00:00",
            coleta_id="lote-1"),
        med("d", "fora_do_ar", quando="2026-12-24T12:03:00+00:00",
            coleta_id="lote-2"),
    ]
    grupos = correlacao_simultanea(ms, {})
    assert len(grupos) == 1
    assert grupos[0]["coleta_id"] == "lote-1"
    assert grupos[0]["servicos_afetados"] == ["a", "b", "c"]


def test_disponibilidade_temporal_pondera_tempo_e_respeita_teto_e_gap():
    agora = datetime(2026, 12, 23, tzinfo=timezone.utc)
    ms = [
        med("a", "operacional", 100, "2026-12-22T00:00:00+00:00"),
        med("a", "fora_do_ar", quando="2026-12-22T00:30:00+00:00"),
        med("a", "bloqueado", 50, "2026-12-22T01:00:00+00:00"),
        med("a", "operacional", 100, "2026-12-22T03:00:00+00:00"),
    ]
    d = disponibilidade_temporal(ms, agora=agora, janela_dias=1)
    # 30 min no ar + 30 min fora + teto de 45 min no ar.
    assert d["tempo_no_ar_s"] == 75 * 60
    assert d["tempo_fora_s"] == 30 * 60
    assert d["tempo_inconclusivo_s"] == 45 * 60
    assert d["disponibilidade"] == round(75 / 105, 6)
    assert d["cobertura"] == round(105 / 1440, 6)
    assert d["tempo_nao_observado_s"] == (1440 - 105) * 60
    assert d["provisorio"] is True
    assert d["dentro_do_slo"] is None
    assert d["inconclusivas"] == 1


def test_disponibilidade_temporal_cobertura_suficiente_da_veredito():
    agora = datetime(2026, 12, 22, 2, tzinfo=timezone.utc)
    ms = [
        med("a", "operacional", 100, "2026-12-22T00:00:00+00:00"),
        med("a", "operacional", 100, "2026-12-22T00:30:00+00:00"),
        med("a", "operacional", 100, "2026-12-22T01:00:00+00:00"),
        med("a", "operacional", 100, "2026-12-22T01:30:00+00:00"),
    ]
    d = disponibilidade_temporal(ms, agora=agora, janela_dias=2 / 24)
    assert d["disponibilidade"] == 1.0
    assert d["cobertura"] == 1.0
    assert d["provisorio"] is False
    assert d["dentro_do_slo"] is True
    assert d["error_budget_restante"] == 1.0


def test_agregada_temporal_pondera_segundos_nao_media_simples():
    agora = datetime(2026, 12, 22, 2, tzinfo=timezone.utc)
    por_servico = {
        "a": [med("a", "operacional", 100, "2026-12-22T00:00:00+00:00"),
              med("a", "operacional", 100, "2026-12-22T00:30:00+00:00"),
              med("a", "operacional", 100, "2026-12-22T01:00:00+00:00"),
              med("a", "operacional", 100, "2026-12-22T01:30:00+00:00")],
        "b": [med("b", "fora_do_ar", quando="2026-12-22T01:30:00+00:00")],
    }
    d = disponibilidade_temporal_agregada(
        por_servico, agora=agora, janela_dias=2 / 24)
    # Média simples seria 50%; por segundos observados é 120/(120+30).
    assert d["disponibilidade"] == 0.8
    assert d["servicos_com_tempo_observado"] == 2
