"""Sondagem leve e respeitosa de endpoints públicos.

Uma requisição GET por serviço por coleta, User-Agent identificável,
timeout curto e concorrência limitada. Bloqueio (403/429) é tratado
como "bloqueado/desconhecido" — nunca como queda confirmada e nunca
contornado.
"""
from __future__ import annotations

import socket
import ssl
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests

from .catalogo import Servico

USER_AGENT = (
    "CaiuAi-NOC/0.1 (+https://github.com/1nocente/caiu-ai; "
    "monitoramento publico leve, 1 requisicao por coleta)"
)
TIMEOUT_S = 12
MAX_CONCORRENCIA = 6
# Latência absoluta acima disto já indica degradação, mesmo sem baseline.
LIMIAR_DEGRADADO_MS = 4000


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
    extras: dict = field(default_factory=dict)

    def para_dict(self) -> dict:
        d = asdict(self)
        d.pop("extras", None)
        return d


def classificar(http_status: int | None, latencia_ms: float | None,
                erro: str | None) -> tuple[str, str]:
    """Classificação explicável a partir do resultado bruto da sondagem."""
    if erro:
        if erro == "dns":
            # Um único coletor não resolveu o nome: pode ser o DNS do
            # próprio coletor, não o serviço. Inconclusivo, nunca queda.
            return ("desconhecido",
                    "falha de DNS a partir do coletor; não confirma queda")
        if erro in ("timeout", "conexao_recusada"):
            return "fora_do_ar", f"falha de rede ({erro})"
        return "desconhecido", f"erro não conclusivo ({erro})"
    if http_status is None:
        return "desconhecido", "sem resposta HTTP"
    if http_status in (401, 403, 429):
        return ("bloqueado",
                f"HTTP {http_status}: o serviço recusou a sondagem "
                "(proteção anti-bot/limite); não é queda confirmada")
    if http_status >= 500:
        return "fora_do_ar", f"HTTP {http_status}: erro do servidor"
    if 200 <= http_status < 400:
        if latencia_ms is not None and latencia_ms > LIMIAR_DEGRADADO_MS:
            return ("degradado",
                    f"HTTP {http_status} em {latencia_ms:.0f} ms "
                    f"(acima de {LIMIAR_DEGRADADO_MS} ms)")
        return "operacional", f"HTTP {http_status}"
    return "desconhecido", f"HTTP {http_status} inesperado"


def _dns_e_tls(host: str, timeout_s: float = TIMEOUT_S) -> tuple[float | None, int | None, str | None]:
    """Resolve DNS (tempo) e lê validade do certificado TLS, se possível."""
    dns_ms: float | None = None
    tls_dias: int | None = None
    try:
        t0 = time.perf_counter()
        socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        dns_ms = round((time.perf_counter() - t0) * 1000, 1)
    except OSError:
        return None, None, "dns"
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=timeout_s) as sock:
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


def sondar(servico: Servico, sessao: requests.Session | None = None,
           timeout_s: float = TIMEOUT_S) -> Medicao:
    agora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    host = urlparse(servico.url).hostname or ""
    dns_ms, tls_dias, erro_dns = _dns_e_tls(host, timeout_s)
    if erro_dns:
        status, motivo = classificar(None, None, erro_dns)
        return Medicao(servico.id, agora, status, motivo, dns_ms=dns_ms,
                       tls_dias_restantes=tls_dias, erro=erro_dns)
    http = sessao or requests.Session()
    t0 = time.perf_counter()
    try:
        resp = http.get(servico.url, headers={"User-Agent": USER_AGENT},
                        timeout=timeout_s, allow_redirects=True, stream=True)
        latencia = round((time.perf_counter() - t0) * 1000, 1)
        codigo, url_final = resp.status_code, resp.url
        resp.close()  # não baixamos o corpo: sondagem leve
    except requests.Timeout:
        status, motivo = classificar(None, None, "timeout")
        return Medicao(servico.id, agora, status, motivo, dns_ms=dns_ms,
                       tls_dias_restantes=tls_dias, erro="timeout")
    except requests.ConnectionError:
        status, motivo = classificar(None, None, "conexao_recusada")
        return Medicao(servico.id, agora, status, motivo, dns_ms=dns_ms,
                       tls_dias_restantes=tls_dias, erro="conexao_recusada")
    except requests.RequestException as exc:  # inconclusivo, sem inventar queda
        status, motivo = classificar(None, None, type(exc).__name__)
        return Medicao(servico.id, agora, status, motivo, dns_ms=dns_ms,
                       tls_dias_restantes=tls_dias, erro=type(exc).__name__)
    status, motivo = classificar(codigo, latencia, None)
    if tls_dias is not None and tls_dias < 0 and status == "operacional":
        status, motivo = "degradado", "certificado TLS expirado"
    return Medicao(servico.id, agora, status, motivo, http_status=codigo,
                   latencia_ms=latencia, dns_ms=dns_ms,
                   tls_dias_restantes=tls_dias, url_final=url_final)


def sondar_todos(servicos: list[Servico] | tuple[Servico, ...],
                 timeout_s: float = TIMEOUT_S,
                 concorrencia: int = MAX_CONCORRENCIA) -> list[Medicao]:
    with ThreadPoolExecutor(max_workers=concorrencia) as pool:
        return list(pool.map(lambda s: sondar(s, timeout_s=timeout_s), servicos))
