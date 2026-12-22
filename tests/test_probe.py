from caiu_ai.probe import classificar


def test_operacional():
    assert classificar(200, 300, None)[0] == "operacional"
    assert classificar(302, 300, None)[0] == "operacional"


def test_degradado_por_latencia_absoluta():
    status, motivo = classificar(200, 9000, None)
    assert status == "degradado" and "9000" in motivo


def test_bloqueio_nunca_e_queda():
    for codigo in (401, 403, 429):
        status, motivo = classificar(codigo, 200, None)
        assert status == "bloqueado"
        assert "não é queda confirmada" in motivo


def test_erro_servidor_e_rede_sao_fora_do_ar():
    assert classificar(503, 100, None)[0] == "fora_do_ar"
    assert classificar(None, None, "timeout")[0] == "fora_do_ar"
    # DNS falhando num único coletor é inconclusivo, não queda.
    assert classificar(None, None, "dns")[0] == "desconhecido"


def test_inconclusivo_e_desconhecido():
    assert classificar(418, 100, None)[0] == "desconhecido"
    assert classificar(None, None, "SSLError")[0] == "desconhecido"
    assert classificar(None, None, None)[0] == "desconhecido"
