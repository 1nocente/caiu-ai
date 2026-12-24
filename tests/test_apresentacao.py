from datetime import datetime, timedelta, timezone

from caiu_ai.apresentacao import (avaliar_frescor, fmt_latencia,
                                  fmt_momento_br, fmt_percentual,
                                  segundos_para_atualizar)

AGORA = datetime(2026, 12, 22, 23, 33, tzinfo=timezone.utc)


def test_frescor_fresco_atrasado_critico():
    assert avaliar_frescor(AGORA.isoformat(), AGORA)["nivel"] == "fresco"
    uma_hora = (AGORA - timedelta(minutes=63)).isoformat()
    assert avaliar_frescor(uma_hora, AGORA)["nivel"] == "atrasado"
    tres_horas = (AGORA - timedelta(hours=3)).isoformat()
    assert avaliar_frescor(tres_horas, AGORA)["nivel"] == "critico"


def test_formatacao_pt_br():
    assert fmt_percentual(1.0) == "100,0%"
    assert fmt_percentual(None) == "sem dados"
    assert fmt_latencia(427.4) == "427 ms"
    assert fmt_latencia(None) == "—"
    assert fmt_momento_br("2026-12-22T23:33:00+00:00") == "22/12/2026 20:33 (Brasília)"


def test_cooldown_da_atualizacao_manual():
    assert segundos_para_atualizar(None, AGORA) == 0
    assert segundos_para_atualizar(AGORA - timedelta(seconds=10), AGORA) == 50
    assert segundos_para_atualizar(AGORA - timedelta(seconds=60), AGORA) == 0
    assert segundos_para_atualizar(AGORA - timedelta(seconds=90), AGORA) == 0
