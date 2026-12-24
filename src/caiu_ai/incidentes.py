"""Incidentes a partir da série de medições.

Um incidente abre após FALHAS_PARA_ABRIR medições conclusivas
"fora_do_ar" do mesmo serviço sem resposta válida entre elas e fecha
na primeira medição "operacional"/"degradado".

"Bloqueado"/"desconhecido" não abre, não fecha e não reseta a
sequência. Se um incidente aberto só recebe medições inconclusivas
depois, ou a última evidência conclusiva fica velha, ele continua
aberto e é marcado como sem recuperação confirmada; nunca é fechado
automaticamente sem uma resposta válida.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

FALHAS_PARA_ABRIR = 2
LIMITE_SEM_RECUPERACAO_MIN = 90


def _momento(medicao: dict) -> datetime | None:
    try:
        quando = datetime.fromisoformat(str(medicao["coletado_em"]))
    except (KeyError, TypeError, ValueError):
        return None
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return quando


def detectar_incidentes(
        medicoes: list[dict], *, agora: datetime | None = None,
        limite_sem_recuperacao_min: float = LIMITE_SEM_RECUPERACAO_MIN,
        ) -> list[dict]:
    """Detecta incidentes e distingue recuperação não confirmada.

    ``agora`` é a referência para envelhecer a última evidência
    conclusiva. Sem ``agora``, usa a medição mais recente do conjunto,
    para uma leitura histórica não fingir que foi feita agora.
    """
    if limite_sem_recuperacao_min < 0:
        raise ValueError("limite_sem_recuperacao_min não pode ser negativo")
    por_servico: dict[str, list[dict]] = defaultdict(list)
    momentos: list[datetime] = []
    for medicao in medicoes:
        por_servico[medicao["servico_id"]].append(medicao)
        momento = _momento(medicao)
        if momento is not None:
            momentos.append(momento)
    referencia = agora or (max(momentos) if momentos else None)
    if referencia is not None and referencia.tzinfo is None:
        referencia = referencia.replace(tzinfo=timezone.utc)

    incidentes: list[dict] = []
    for sid, ms in por_servico.items():
        ms = sorted(ms, key=lambda m: (
            _momento(m) or datetime.max.replace(tzinfo=timezone.utc),
            str(m.get("coletado_em", ""))))
        falhas_seguidas = 0
        aberto: dict | None = None
        for medicao in ms:
            status = medicao.get("status")
            if status == "fora_do_ar":
                falhas_seguidas += 1
                if aberto is None and falhas_seguidas >= FALHAS_PARA_ABRIR:
                    aberto = {
                        "servico_id": sid,
                        "inicio": medicao["coletado_em"],
                        "fim": None,
                        "status": "aberto",
                        "estado_detalhado": "aberto",
                        "motivo": medicao.get("motivo", ""),
                        "medicoes_fora": falhas_seguidas,
                        "ultima_evidencia_conclusiva": medicao["coletado_em"],
                        "medicoes_inconclusivas_apos_abertura": 0,
                        "recuperacao_confirmada": False,
                        "sem_recuperacao_confirmada": False,
                    }
                elif aberto is not None:
                    aberto["medicoes_fora"] += 1
                    aberto["ultima_evidencia_conclusiva"] = medicao["coletado_em"]
            elif status in ("operacional", "degradado"):
                falhas_seguidas = 0
                if aberto is not None:
                    aberto["fim"] = medicao["coletado_em"]
                    aberto["status"] = "resolvido"
                    aberto["estado_detalhado"] = "resolvido"
                    aberto["ultima_evidencia_conclusiva"] = medicao["coletado_em"]
                    aberto["recuperacao_confirmada"] = True
                    aberto["sem_recuperacao_confirmada"] = False
                    incidentes.append(aberto)
                    aberto = None
            elif aberto is not None:
                aberto["medicoes_inconclusivas_apos_abertura"] += 1
        if aberto is not None:
            ultima = _momento({"coletado_em": aberto["ultima_evidencia_conclusiva"]})
            velha = (
                referencia is not None and ultima is not None
                and (referencia - ultima).total_seconds()
                > limite_sem_recuperacao_min * 60)
            sem_recuperacao = bool(
                aberto["medicoes_inconclusivas_apos_abertura"] or velha)
            aberto["sem_recuperacao_confirmada"] = sem_recuperacao
            aberto["estado_detalhado"] = (
                "aberto_sem_recuperacao_confirmada" if sem_recuperacao
                else "aberto")
            incidentes.append(aberto)
    return sorted(incidentes, key=lambda i: i["inicio"], reverse=True)
