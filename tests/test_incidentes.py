from caiu_ai.incidentes import detectar_incidentes


def med(status, hora, sid="a"):
    return {"servico_id": sid, "status": status,
            "coletado_em": f"2026-12-22T{hora}:00+00:00", "motivo": "x"}


def test_falha_isolada_nao_abre_incidente():
    ms = [med("operacional", "10:00"), med("fora_do_ar", "10:30"),
          med("operacional", "11:00")]
    assert detectar_incidentes(ms) == []


def test_duas_falhas_abrem_e_recuperacao_fecha():
    ms = [med("fora_do_ar", "10:00"), med("fora_do_ar", "10:30"),
          med("fora_do_ar", "11:00"), med("operacional", "11:30")]
    (inc,) = detectar_incidentes(ms)
    assert inc["status"] == "resolvido"
    assert inc["inicio"] == "2026-12-22T10:30:00+00:00"
    assert inc["fim"] == "2026-12-22T11:30:00+00:00"
    assert inc["medicoes_fora"] == 3


def test_incidente_aberto_e_bloqueio_ignorado():
    ms = [med("fora_do_ar", "10:00"), med("bloqueado", "10:30"),
          med("fora_do_ar", "11:00")]
    (inc,) = detectar_incidentes(ms)
    assert inc["status"] == "aberto" and inc["fim"] is None
