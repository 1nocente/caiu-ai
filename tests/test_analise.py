from caiu_ai.analise import (avaliar_degradacao, baseline,
                             correlacao_simultanea, disponibilidade, ranking)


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
    ms = ([med("rapido", "operacional", 100)] * 10
          + [med("lento", "operacional", 900)] * 10
          + [med("instavel", "operacional", 100)] * 5
          + [med("instavel", "fora_do_ar")] * 5)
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
