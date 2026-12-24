import threading
import time

import pytest
import requests

from caiu_ai.catalogo import Servico
from caiu_ai.probe import (_classificar_erro_conexao, _url_sem_parametros,
                           classificar, normalizar_timeout, sondar,
                           sondar_todos)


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


def test_desafio_anti_bot_com_http_200_e_bloqueado():
    for url in (
        "https://www.mercadolivre.com.br/captcha/wall/web-risk-verification?tid=x",
        "https://www.mercadolivre.com.br/gz/account-verification?tid=x",
    ):
        status, motivo = classificar(200, 300, None, url)
        assert status == "bloqueado"
        assert "desafio anti-bot" in motivo
    # Login comum não é automaticamente bloqueio.
    assert classificar(200, 300, None,
                       "https://exemplo.com/login")[0] == "operacional"


def test_erros_ambiguos_de_conexao_nao_sao_queda():
    casos = {
        "Connection reset by peer": "conexao_interrompida",
        "Remote end closed connection without response": "conexao_interrompida",
        "Temporary failure in name resolution": "dns",
        "Network is unreachable": "rede_coletor",
        "erro estranho do coletor": "conexao_inconclusiva",
    }
    for mensagem, esperado in casos.items():
        erro = _classificar_erro_conexao(requests.ConnectionError(mensagem))
        assert erro == esperado
        assert classificar(None, None, erro)[0] == "desconhecido"
    erro = _classificar_erro_conexao(
        requests.ConnectionError("Connection refused"))
    assert erro == "conexao_recusada"
    assert classificar(None, None, erro)[0] == "fora_do_ar"
    for erro in ("tls", "proxy"):
        assert classificar(None, None, erro)[0] == "desconhecido"


def test_url_final_remove_parametros_de_rastreio():
    assert _url_sem_parametros(
        "https://exemplo.com/gz/account-verification?tid=abc#x"
    ) == "https://exemplo.com/gz/account-verification"


class _RespostaFalsa:
    status_code = 200
    url = "https://exemplo.com/captcha/wall?tid=segredo-de-rastreio"

    def close(self):
        pass


class _SessaoFalsa:
    def get(self, *args, **kwargs):
        return _RespostaFalsa()


class _SessaoErro:
    def __init__(self, erro):
        self.erro = erro

    def get(self, *args, **kwargs):
        raise self.erro


def test_sondar_captcha_e_erros_com_mock(monkeypatch):
    servico = Servico("exemplo", "Exemplo", "Teste",
                      "https://exemplo.com", "fixture")
    monkeypatch.setattr("caiu_ai.probe._dns_e_tls",
                        lambda host, timeout_s: (1.0, 30, None))
    medicao = sondar(servico, sessao=_SessaoFalsa(), coleta_id="lote-1")
    assert medicao.status == "bloqueado"
    assert medicao.url_final == "https://exemplo.com/captcha/wall"
    assert medicao.coleta_id == "lote-1"

    for erro, status, codigo in (
        (requests.exceptions.SSLError("certificado inválido"), "desconhecido", "tls"),
        (requests.exceptions.ProxyError("proxy caiu"), "desconhecido", "proxy"),
        (requests.ConnectionError("Connection reset by peer"),
         "desconhecido", "conexao_interrompida"),
        (requests.ConnectionError("Connection refused"),
         "fora_do_ar", "conexao_recusada"),
    ):
        medicao = sondar(servico, sessao=_SessaoErro(erro))
        assert (medicao.status, medicao.erro) == (status, codigo)


def test_sondar_todos_usa_um_coleta_id(monkeypatch):
    servicos = [
        Servico("a", "A", "Teste", "https://a.exemplo.com", "fixture"),
        Servico("b", "B", "Teste", "https://b.exemplo.com", "fixture"),
    ]
    monkeypatch.setattr("caiu_ai.probe._dns_e_tls",
                        lambda host, timeout_s: (1.0, 30, None))
    monkeypatch.setattr("caiu_ai.probe.requests.Session", _SessaoFalsa)
    medicoes = sondar_todos(servicos, concorrencia=2)
    assert len({m.coleta_id for m in medicoes}) == 1
    assert medicoes[0].coleta_id


def test_timeout_conexao_leitura_separado_e_validado(monkeypatch):
    assert normalizar_timeout(12) == (4.0, 8.0)
    assert normalizar_timeout(6) == (2.0, 4.0)
    assert normalizar_timeout((1.5, 3.5)) == (1.5, 3.5)
    with pytest.raises(ValueError):
        normalizar_timeout((0, 3))
    with pytest.raises(ValueError):
        normalizar_timeout((1, 2, 3))

    capturado = {}

    class SessaoCaptura:
        def get(self, *args, **kwargs):
            capturado["timeout"] = kwargs["timeout"]
            resposta = _RespostaFalsa()
            resposta.status_code = 403
            resposta.url = "https://exemplo.com/"
            return resposta

    def dns(host, timeout_s):
        capturado["dns_timeout"] = timeout_s
        return 1.0, 30, None

    monkeypatch.setattr("caiu_ai.probe._dns_e_tls", dns)
    servico = Servico("exemplo", "Exemplo", "Teste",
                      "https://exemplo.com", "fixture")
    medicao = sondar(servico, sessao=SessaoCaptura(), timeout_s=(2, 4))
    assert capturado == {"dns_timeout": 2.0, "timeout": (2.0, 4.0)}
    assert medicao.status == "bloqueado"  # HTTP 403 nunca é queda


def test_sondar_dns_e_timeout_com_mock(monkeypatch):
    servico = Servico("exemplo", "Exemplo", "Teste",
                      "https://exemplo.com", "fixture")
    monkeypatch.setattr("caiu_ai.probe._dns_e_tls",
                        lambda host, timeout_s: (None, None, "dns"))
    medicao = sondar(servico, sessao=_SessaoFalsa())
    assert (medicao.status, medicao.erro) == ("desconhecido", "dns")

    monkeypatch.setattr("caiu_ai.probe._dns_e_tls",
                        lambda host, timeout_s: (1.0, 30, None))
    medicao = sondar(
        servico,
        sessao=_SessaoErro(requests.exceptions.ConnectTimeout("lento")),
        timeout_s=(2, 4))
    assert (medicao.status, medicao.erro) == ("fora_do_ar", "timeout")


def test_sondar_todos_sessao_por_thread_teto_e_fechamento(monkeypatch):
    trava = threading.Lock()
    estado = {"ativas": 0, "max_ativas": 0, "sessoes": []}

    class SessaoContada:
        def __init__(self):
            self.thread_id = None
            self.fechada = False
            with trava:
                estado["sessoes"].append(self)

        def get(self, *args, **kwargs):
            assert kwargs["timeout"] == (2.0, 4.0)
            with trava:
                if self.thread_id is None:
                    self.thread_id = threading.get_ident()
                assert self.thread_id == threading.get_ident()
                estado["ativas"] += 1
                estado["max_ativas"] = max(
                    estado["max_ativas"], estado["ativas"])
            time.sleep(0.02)
            with trava:
                estado["ativas"] -= 1
            resposta = _RespostaFalsa()
            resposta.status_code = 200
            resposta.url = "https://exemplo.com/"
            return resposta

        def close(self):
            self.fechada = True

    servicos = [
        Servico(f"s{i}", f"S{i}", "Teste",
                f"https://s{i}.exemplo.com", "fixture")
        for i in range(12)
    ]
    monkeypatch.setattr("caiu_ai.probe._dns_e_tls",
                        lambda host, timeout_s: (1.0, 30, None))
    monkeypatch.setattr("caiu_ai.probe.requests.Session", SessaoContada)
    medicoes = sondar_todos(
        servicos, timeout_s=(2, 4), concorrencia=99)
    assert len(medicoes) == 12
    assert estado["max_ativas"] <= 6
    assert 1 <= len(estado["sessoes"]) <= 6
    assert all(sessao.fechada for sessao in estado["sessoes"])
