"""Sondagem leve e respeitosa de endpoints públicos.

Uma requisição GET por serviço por coleta, User-Agent identificável,
timeout curto e concorrência limitada. Bloqueio anti-bot — inclusive
desafio servido com HTTP 200 — é tratado como "bloqueado", nunca como
queda confirmada e nunca contornado. Erros ambíguos do coletor viram
"desconhecido", não falso vermelho.
"""
from __future__ import annotations

import queue
import socket
import ssl
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from urllib.parse import urlparse, urlunparse

import requests
from requests import exceptions as requests_exceptions

from .catalogo import Servico

USER_AGENT = (
    "CaiuAi-NOC/0.1 (+https://github.com/1nocente/caiu-ai; "
    "monitoramento publico leve, 1 requisicao por coleta)"
)
TIMEOUT_S = 12
# Timeout HTTP separado: conectar e ler a resposta são esperas
# diferentes. O padrão preserva o teto histórico aproximado de 12 s.
TIMEOUT_CONEXAO_S = 4.0
TIMEOUT_LEITURA_S = 8.0
TIMEOUT_HTTP = (TIMEOUT_CONEXAO_S, TIMEOUT_LEITURA_S)
MAX_CONCORRENCIA = 6
# Latência absoluta acima disto já indica degradação, mesmo sem baseline.
LIMIAR_DEGRADADO_MS = 4000

# Trechos de caminho que indicam desafio anti-bot/verificação, mesmo
# quando o serviço responde HTTP 200. A lista é deliberadamente
# específica para não confundir login/autenticação comum com bloqueio.
MARCADORES_DESAFIO_ANTI_BOT = (
    "captcha",
    "account-verification",
    "web-risk-verification",
    "human-verification",
    "verify-human",
    "bot-check",
    "security-check",
    "/challenge",
)


@dataclass
class Medicao:
    servico_id: str
    coletado_em: str  # ISO 8601 UTC
    status: str  # operacional | degradado | fora_do_ar | bloqueado | desconhecido
    motivo: str
    http_status: int | None = None
    latencia_ms: float | None = None
    dns_ms: float | None = None
    tls_dias_restantes: int | None = None
    url_final: str | None = None
    erro: str | None = None
    origem: str = "real"  # real | exemplo
    coleta_id: str | None = None
    extras: dict = field(default_factory=dict)

    def para_dict(self) -> dict:
        d = asdict(self)
        d.pop("extras", None)
        return d


def normalizar_timeout(
        timeout_s: float | tuple[float, float] = TIMEOUT_S,
        ) -> tuple[float, float]:
    """Normaliza timeout escalar ou (conexão, leitura).

    Um escalar continua aceito por compatibilidade e é dividido na
    proporção histórica 1:2 (12 s -> 4 s de conexão + 8 s de leitura;
    ao vivo, 6 s -> 2 s + 4 s). Tupla é validada e usada como veio.
    """
    if isinstance(timeout_s, tuple):
        if len(timeout_s) != 2:
            raise ValueError("timeout deve ser escalar ou (conexão, leitura)")
        conexao, leitura = (float(timeout_s[0]), float(timeout_s[1]))
    else:
        total = float(timeout_s)
        conexao = total / 3
        leitura = total - conexao
    if conexao <= 0 or leitura <= 0:
        raise ValueError("timeouts de conexão e leitura devem ser positivos")
    return conexao, leitura


def _url_sem_parametros(url: str | None) -> str | None:
    """Remove query/fragmento antes de versionar a URL final.

    O caminho basta como evidência de redirecionamento/desafio; parâmetros
    podem carregar identificadores de rastreio de terceiros.
    """
    if not url:
        return None
    partes = urlparse(url)
    return urlunparse((partes.scheme, partes.netloc, partes.path, "", "", ""))


def _eh_desafio_anti_bot(url_final: str | None) -> bool:
    if not url_final:
        return False
    caminho = urlparse(url_final).path.lower()
    return any(marcador in caminho for marcador in MARCADORES_DESAFIO_ANTI_BOT)


def classificar(http_status: int | None, latencia_ms: float | None,
                erro: str | None,
                url_final: str | None = None) -> tuple[str, str]:
    """Classificação explicável a partir do resultado bruto da sondagem."""
    if erro:
        if erro == "dns":
            # Um único coletor não resolveu o nome: pode ser o DNS do
            # próprio coletor, não o serviço. Inconclusivo, nunca queda.
            return ("desconhecido",
                    "falha de DNS a partir do coletor; não confirma queda")
        if erro in ("timeout", "conexao_recusada"):
            return "fora_do_ar", f"falha de rede ({erro})"
        motivos = {
            "tls": "falha TLS a partir do coletor; não confirma queda",
            "proxy": "falha de proxy do coletor; não confirma queda",
            "conexao_interrompida": (
                "conexão interrompida durante a sondagem; "
                "não confirma queda"),
            "rede_coletor": (
                "falha de rede a partir do coletor; não confirma queda"),
            "conexao_inconclusiva": (
                "falha de conexão inconclusiva; não confirma queda"),
        }
        return "desconhecido", motivos.get(erro, f"erro não conclusivo ({erro})")
    if http_status is None:
        return "desconhecido", "sem resposta HTTP"
    if http_status in (401, 403, 429):
        return ("bloqueado",
                f"HTTP {http_status}: o serviço recusou a sondagem "
                "(proteção anti-bot/limite); não é queda confirmada")
    if 200 <= http_status < 400 and _eh_desafio_anti_bot(url_final):
        return ("bloqueado",
                f"HTTP {http_status} com desafio anti-bot/verificação; "
                "não é queda confirmada")
    if http_status >= 500:
        return "fora_do_ar", f"HTTP {http_status}: erro do servidor"
    if 200 <= http_status < 400:
        if latencia_ms is not None and latencia_ms > LIMIAR_DEGRADADO_MS:
            return ("degradado",
                    f"HTTP {http_status} em {latencia_ms:.0f} ms "
                    f"(acima de {LIMIAR_DEGRADADO_MS} ms)")
        return "operacional", f"HTTP {http_status}"
    return "desconhecido", f"HTTP {http_status} inesperado"


def _classificar_erro_conexao(exc: BaseException) -> str:
    """Traduz ConnectionError sem transformar ambiguidade em queda.

    Só recusa explícita vira ``conexao_recusada``. Reset, aborto, DNS em
    redirecionamento, rota/proxy e demais falhas são inconclusivas a
    partir de um único coletor.
    """
    textos: list[str] = []
    atual: BaseException | None = exc
    vistos: set[int] = set()
    while atual is not None and id(atual) not in vistos:
        vistos.add(id(atual))
        textos.append(str(atual).lower())
        if isinstance(atual, OSError) and atual.errno is not None:
            textos.append(f"errno {atual.errno}")
        atual = atual.__cause__ or atual.__context__
    texto = " | ".join(textos)

    if any(trecho in texto for trecho in (
            "name resolution", "name or service not known",
            "temporary failure in name resolution", "getaddrinfo failed",
            "nodename nor servname", "no address associated with hostname")):
        return "dns"
    if any(trecho in texto for trecho in (
            "connection refused", "econnrefused", "errno 111",
            "errno 10061", "actively refused")):
        return "conexao_recusada"
    if any(trecho in texto for trecho in (
            "connection reset", "reset by peer", "econnreset",
            "errno 104", "errno 10054", "connection aborted",
            "remote end closed connection", "broken pipe")):
        return "conexao_interrompida"
    if any(trecho in texto for trecho in (
            "network is unreachable", "no route to host", "errno 101",
            "errno 113", "errno 10051", "errno 10065")):
        return "rede_coletor"
    return "conexao_inconclusiva"


def _resolver_dns(host: str, timeout_s: float) -> float:
    """Resolve DNS com teto de tempo.

    ``socket.getaddrinfo`` não aceita timeout. A resolução roda numa
    thread daemon para um resolvedor travado não prender a coleta
    inteira; se estourar o prazo, o resultado é inconclusivo.
    """
    resultado: queue.Queue[tuple[bool, float | BaseException]] = queue.Queue(maxsize=1)

    def resolver() -> None:
        inicio = time.perf_counter()
        try:
            socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        except BaseException as exc:  # devolvido à thread principal
            resultado.put((False, exc))
        else:
            resultado.put((True, (time.perf_counter() - inicio) * 1000))

    thread = threading.Thread(target=resolver, daemon=True,
                              name=f"dns-{host}")
    thread.start()
    try:
        ok, valor = resultado.get(timeout=max(timeout_s, 0.01))
    except queue.Empty as exc:
        raise TimeoutError(f"DNS excedeu {timeout_s:g}s") from exc
    if not ok:
        raise valor  # type: ignore[misc]
    return round(float(valor), 1)


def _dns_e_tls(host: str, timeout_s: float = TIMEOUT_S) -> tuple[float | None, int | None, str | None]:
    """Resolve DNS (tempo) e lê validade do certificado TLS, se possível."""
    try:
        dns_ms = _resolver_dns(host, timeout_s)
    except (OSError, TimeoutError):
        return None, None, "dns"

    tls_dias: int | None = None
    try:
        # Contexto sem verificação só para ler a data do certificado,
        # inclusive expirado. A requisição HTTP continua verificando TLS
        # normalmente; nada aqui contorna a validação do serviço.
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection((host, 443), timeout=timeout_s) as sock:
            sock.settimeout(timeout_s)
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                cert = ssock.getpeercert()
        fim = cert.get("notAfter")
        if fim:
            expira = datetime.strptime(fim, "%b %d %H:%M:%S %Y %Z")
            expira = expira.replace(tzinfo=timezone.utc)
            tls_dias = (expira - datetime.now(timezone.utc)).days
    except (OSError, ssl.SSLError, ValueError):
        tls_dias = None  # TLS ilegível não condena o serviço
    return dns_ms, tls_dias, None


def _com_tls_expirado(status: str, motivo: str,
                      tls_dias: int | None) -> tuple[str, str]:
    if tls_dias is None or tls_dias >= 0:
        return status, motivo
    if status in ("operacional", "desconhecido"):
        return "degradado", "certificado TLS expirado"
    if "certificado TLS expirado" not in motivo:
        return status, f"{motivo}; certificado TLS expirado"
    return status, motivo


def sondar(servico: Servico, sessao: requests.Session | None = None,
           timeout_s: float | tuple[float, float] = TIMEOUT_S,
           coleta_id: str | None = None) -> Medicao:
    timeout_http = normalizar_timeout(timeout_s)
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    host = urlparse(servico.url).hostname or ""
    # DNS/TLS usam o orçamento de conexão; a leitura HTTP tem o seu.
    dns_ms, tls_dias, erro_dns = _dns_e_tls(host, timeout_http[0])
    if erro_dns:
        status, motivo = classificar(None, None, erro_dns)
        return Medicao(servico.id, agora, status, motivo, dns_ms=dns_ms,
                       tls_dias_restantes=tls_dias, erro=erro_dns,
                       coleta_id=coleta_id)
    http = sessao or requests.Session()
    t0 = time.perf_counter()
    try:
        resp = http.get(servico.url, headers={"User-Agent": USER_AGENT},
                        timeout=timeout_http, allow_redirects=True, stream=True)
        latencia = round((time.perf_counter() - t0) * 1000, 1)
        codigo = resp.status_code
        url_final = _url_sem_parametros(resp.url)
        resp.close()  # não baixamos o corpo: sondagem leve
    except requests.Timeout:
        status, motivo = classificar(None, None, "timeout")
        return Medicao(servico.id, agora, status, motivo, dns_ms=dns_ms,
                       tls_dias_restantes=tls_dias, erro="timeout",
                       coleta_id=coleta_id)
    except requests_exceptions.SSLError:
        status, motivo = _com_tls_expirado(
            *classificar(None, None, "tls"), tls_dias)
        return Medicao(servico.id, agora, status, motivo, dns_ms=dns_ms,
                       tls_dias_restantes=tls_dias, erro="tls",
                       coleta_id=coleta_id)
    except requests_exceptions.ProxyError:
        status, motivo = classificar(None, None, "proxy")
        return Medicao(servico.id, agora, status, motivo, dns_ms=dns_ms,
                       tls_dias_restantes=tls_dias, erro="proxy",
                       coleta_id=coleta_id)
    except requests.ConnectionError as exc:
        erro = _classificar_erro_conexao(exc)
        status, motivo = classificar(None, None, erro)
        return Medicao(servico.id, agora, status, motivo, dns_ms=dns_ms,
                       tls_dias_restantes=tls_dias, erro=erro,
                       coleta_id=coleta_id)
    except requests.RequestException as exc:  # inconclusivo, sem inventar queda
        erro = type(exc).__name__
        status, motivo = classificar(None, None, erro)
        return Medicao(servico.id, agora, status, motivo, dns_ms=dns_ms,
                       tls_dias_restantes=tls_dias, erro=erro,
                       coleta_id=coleta_id)
    status, motivo = _com_tls_expirado(
        *classificar(codigo, latencia, None, url_final), tls_dias)
    return Medicao(servico.id, agora, status, motivo, http_status=codigo,
                   latencia_ms=latencia, dns_ms=dns_ms,
                   tls_dias_restantes=tls_dias, url_final=url_final,
                   coleta_id=coleta_id)


def _novo_coleta_id() -> str:
    agora = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{agora}-{uuid.uuid4().hex[:8]}"


def sondar_todos(servicos: list[Servico] | tuple[Servico, ...],
                 timeout_s: float | tuple[float, float] = TIMEOUT_S,
                 concorrencia: int = MAX_CONCORRENCIA,
                 coleta_id: str | None = None) -> list[Medicao]:
    """Sonda um lote com um único ``coleta_id`` para todas as medições.

    Cada thread reutiliza a própria ``requests.Session`` durante o
    lote. Sessões não são compartilhadas entre threads e são fechadas
    ao fim. A concorrência é limitada a ``MAX_CONCORRENCIA`` mesmo se
    o chamador pedir mais, para a política respeitosa não depender de
    quem chama.
    """
    timeout_http = normalizar_timeout(timeout_s)
    trabalhadores = max(1, min(int(concorrencia), MAX_CONCORRENCIA))
    lote = coleta_id or _novo_coleta_id()
    local = threading.local()
    sessoes: list[requests.Session] = []
    trava_sessoes = threading.Lock()

    def sessao_da_thread() -> requests.Session:
        sessao = getattr(local, "sessao", None)
        if sessao is None:
            sessao = requests.Session()
            local.sessao = sessao
            with trava_sessoes:
                sessoes.append(sessao)
        return sessao

    def sondar_um(servico: Servico) -> Medicao:
        return sondar(servico, sessao=sessao_da_thread(),
                      timeout_s=timeout_http, coleta_id=lote)

    try:
        with ThreadPoolExecutor(max_workers=trabalhadores) as pool:
            return list(pool.map(sondar_um, servicos))
    finally:
        for sessao in sessoes:
            fechar = getattr(sessao, "close", None)
            if callable(fechar):
                fechar()
