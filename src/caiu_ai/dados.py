"""Carregamento de dados para o dashboard.

Prefere medições reais; se ainda não houver coleta real suficiente,
usa o exemplo sintético — sempre rotulado na interface.
"""
from __future__ import annotations

from pathlib import Path

from .armazenamento import ler_jsonl

RAIZ = Path(__file__).resolve().parents[2]
ARQUIVO_REAL = RAIZ / "data" / "tratado" / "medicoes.jsonl"
ARQUIVO_EXEMPLO = RAIZ / "data" / "exemplo" / "medicoes_exemplo.jsonl"
MIN_REAIS = 30  # pelo menos uma coleta completa de todos os serviços


def carregar() -> tuple[list[dict], bool]:
    """Retorna (medições, usando_exemplo)."""
    reais = [m for m in ler_jsonl(ARQUIVO_REAL) if m.get("origem") == "real"]
    if len(reais) >= MIN_REAIS:
        return reais, False
    exemplo = ler_jsonl(ARQUIVO_EXEMPLO)
    if exemplo:
        return exemplo, True
    return reais, False


def ultima_por_servico(medicoes: list[dict]) -> dict[str, dict]:
    ultimas: dict[str, dict] = {}
    for m in sorted(medicoes, key=lambda x: x["coletado_em"]):
        ultimas[m["servico_id"]] = m
    return ultimas
