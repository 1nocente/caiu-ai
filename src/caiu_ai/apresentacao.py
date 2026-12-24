"""Formatação pt-BR e frescor da coleta para o dashboard."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

FUSO_BR = ZoneInfo("America/Sao_Paulo")
# Coleta a cada 30 min; tolerância para atraso normal do cron do GitHub.
LIMITE_FRESCO_MIN = 45
LIMITE_ATRASADO_MIN = 90
# O retrato ao vivo já é compartilhado por 5 min; o botão manual não
# pode transformar cliques repetidos em rajadas contra os serviços.
COOLDOWN_ATUALIZACAO_MANUAL_S = 60


def fmt_percentual(valor: float | None, casas: int = 1) -> str:
    if valor is None:
        return "sem dados"
    return f"{valor * 100:.{casas}f}%".replace(".", ",")


def fmt_latencia(valor) -> str:
    if valor is None:
        return "—"
    try:
        return f"{float(valor):.0f} ms"
    except (TypeError, ValueError):
        return "—"


def fmt_momento_br(iso: str) -> str:
    quando = datetime.fromisoformat(iso)
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return quando.astimezone(FUSO_BR).strftime("%d/%m/%Y %H:%M") + " (Brasília)"


def avaliar_frescor(ultima_iso: str, agora: datetime | None = None) -> dict:
    """Classifica o frescor: fresco / atrasado / critico, com idade em min."""
    quando = datetime.fromisoformat(ultima_iso)
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    agora = agora or datetime.now(timezone.utc)
    idade = max(0.0, (agora - quando).total_seconds() / 60)
    if idade <= LIMITE_FRESCO_MIN:
        nivel, rotulo = "fresco", "COLETA EM DIA"
    elif idade <= LIMITE_ATRASADO_MIN:
        nivel, rotulo = "atrasado", "COLETA ATRASADA"
    else:
        nivel, rotulo = "critico", "COLETA PARADA?"
    return {"nivel": nivel, "rotulo": rotulo, "idade_min": round(idade)}


def segundos_para_atualizar(ultima_atualizacao: datetime | None,
                            agora: datetime | None = None,
                            cooldown_s: int = COOLDOWN_ATUALIZACAO_MANUAL_S) -> int:
    """Segundos restantes do cooldown do botão manual (0 = liberado)."""
    if ultima_atualizacao is None:
        return 0
    if ultima_atualizacao.tzinfo is None:
        ultima_atualizacao = ultima_atualizacao.replace(tzinfo=timezone.utc)
    agora = agora or datetime.now(timezone.utc)
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=timezone.utc)
    restante = cooldown_s - (agora - ultima_atualizacao).total_seconds()
    return max(0, int(restante + 0.999))
