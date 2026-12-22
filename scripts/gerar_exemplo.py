"""Gera dados de EXEMPLO sintéticos e rotulados (origem="exemplo").

Servem só para o dashboard abrir com conteúdo antes da primeira
coleta real. Nunca são misturados às medições reais nem apresentados
como medição de verdade. Determinístico (seed fixa).
"""
from __future__ import annotations

import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from caiu_ai.catalogo import SERVICOS  # noqa: E402

DESTINO = (Path(__file__).resolve().parents[1] / "data" / "exemplo"
           / "medicoes_exemplo.jsonl")
DIAS = 7
INTERVALO_MIN = 30


def gerar() -> list[dict]:
    rng = random.Random(42)
    fim = datetime(2026, 12, 22, 22, 0, tzinfo=timezone.utc)
    inicio = fim - timedelta(days=DIAS)
    medicoes: list[dict] = []
    for servico in SERVICOS:
        base = rng.uniform(250, 1100)
        # Um incidente sintético por alguns serviços, para a página
        # de incidentes ter o que mostrar no modo exemplo.
        tem_incidente = rng.random() < 0.35
        incidente_em = inicio + timedelta(
            hours=rng.uniform(10, DIAS * 24 - 10)) if tem_incidente else None
        t = inicio
        while t <= fim:
            em_incidente = (incidente_em is not None
                            and incidente_em <= t < incidente_em + timedelta(hours=2))
            if em_incidente:
                status, lat, http = "fora_do_ar", None, 503
                motivo = "HTTP 503: erro do servidor (exemplo sintético)"
            elif rng.random() < 0.04:
                status, http = "degradado", 200
                lat = round(base * rng.uniform(3, 6), 1)
                motivo = "latência acima do padrão (exemplo sintético)"
            else:
                status, http = "operacional", 200
                lat = round(max(60.0, rng.gauss(base, base * 0.18)), 1)
                motivo = "HTTP 200 (exemplo sintético)"
            medicoes.append({
                "servico_id": servico.id,
                "coletado_em": t.isoformat(timespec="seconds"),
                "status": status,
                "motivo": motivo,
                "http_status": http,
                "latencia_ms": lat,
                "dns_ms": round(rng.uniform(2, 40), 1),
                "tls_dias_restantes": rng.randint(20, 300),
                "url_final": servico.url,
                "erro": None,
                "origem": "exemplo",
            })
            t += timedelta(minutes=INTERVALO_MIN)
    medicoes.sort(key=lambda m: (m["coletado_em"], m["servico_id"]))
    return medicoes


def main() -> int:
    medicoes = gerar()
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    DESTINO.write_text(
        "".join(json.dumps(m, ensure_ascii=False, sort_keys=True) + "\n"
                for m in medicoes), encoding="utf-8")
    print(f"{len(medicoes)} medições de exemplo em {DESTINO}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
