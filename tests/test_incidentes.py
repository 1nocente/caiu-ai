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


def test_inconclusiva_apos_abertura_sem_recuperacao_confirmada():
    ms = [med("fora_do_ar", "10:00"), med("fora_do_ar", "10:30"),
          med("bloqueado", "11:00"), med("desconhecido", "11:30")]
    (inc,) = detectar_incidentes(ms)
    assert inc["status"] == "aberto"
    assert inc["estado_detalhado"] == "aberto_sem_recuperacao_confirmada"
    assert inc["sem_recuperacao_confirmada"] is True
    assert inc["recuperacao_confirmada"] is False
    assert inc["fim"] is None
    assert inc["medicoes_inconclusivas_apos_abertura"] == 2
    assert inc["ultima_evidencia_conclusiva"] == "2026-12-22T10:30:00+00:00"


def test_aberto_velho_sem_recuperacao_e_resposta_valida_confirma():
    from datetime import datetime, timezone
    ms = [med("fora_do_ar", "10:00"), med("fora_do_ar", "10:30")]
    (inc,) = detectar_incidentes(
        ms, agora=datetime(2026, 12, 22, 13, tzinfo=timezone.utc))
    assert inc["sem_recuperacao_confirmada"] is True
    ms.append(med("degradado", "13:00"))
    (inc,) = detectar_incidentes(ms)
    assert inc["status"] == "resolvido"
    assert inc["recuperacao_confirmada"] is True
    assert inc["sem_recuperacao_confirmada"] is False
