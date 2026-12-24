"""Carregamento de dados para o dashboard.

Prefere medições reais somente depois de uma coleta completa dos 30
serviços num mesmo lote. Sem isso, usa o exemplo sintético rotulado.
Linhas corrompidas são contadas e o manifesto SHA-256 é validado;
divergência de manifesto torna o dado real não confiável para exibição
e faz o painel cair para o exemplo, com diagnóstico reportável.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .armazenamento import ler_jsonl_com_diagnostico, validar_manifesto
from .catalogo import SERVICOS

RAIZ = Path(__file__).resolve().parents[2]
ARQUIVO_REAL = RAIZ / "data" / "tratado" / "medicoes.jsonl"
ARQUIVO_EXEMPLO = RAIZ / "data" / "exemplo" / "medicoes_exemplo.jsonl"
JANELA_LOTE_LEGADO_S = 60
IDS_CATALOGO = frozenset(s.id for s in SERVICOS)
# Compatibilidade com o nome antigo; o critério não é mais só contagem.
MIN_REAIS = len(SERVICOS)


def _momento(medicao: dict) -> datetime | None:
    try:
        quando = datetime.fromisoformat(str(medicao["coletado_em"]))
    except (KeyError, TypeError, ValueError):
        return None
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return quando


def maior_cobertura_de_coleta(medicoes: list[dict]) -> int:
    """Maior nº de serviços distintos num mesmo lote de coleta.

    Lotes novos agrupam por ``coleta_id``. Histórico legado, sem id,
    agrupa por janela curta a partir da primeira medição do lote.
    Trinta linhas espalhadas não contam como coleta completa.
    """
    por_coleta: dict[str, set[str]] = defaultdict(set)
    legado: list[tuple[datetime, str]] = []
    for medicao in medicoes:
        servico_id = medicao.get("servico_id")
        if servico_id not in IDS_CATALOGO:
            continue
        coleta_id = medicao.get("coleta_id")
        if coleta_id:
            por_coleta[str(coleta_id)].add(servico_id)
        else:
            momento = _momento(medicao)
            if momento is not None:
                legado.append((momento, servico_id))
    maior = max((len(ids) for ids in por_coleta.values()), default=0)
    legado.sort()
    for indice, (inicio, _) in enumerate(legado):
        ids = set()
        for momento, servico_id in legado[indice:]:
            if (momento - inicio).total_seconds() > JANELA_LOTE_LEGADO_S:
                break
            ids.add(servico_id)
        maior = max(maior, len(ids))
    return maior


def tem_coleta_completa(medicoes: list[dict]) -> bool:
    return maior_cobertura_de_coleta(medicoes) >= len(SERVICOS)


def carregar_com_diagnostico() -> tuple[list[dict], bool, dict]:
    """Retorna (medições, usando_exemplo, diagnóstico de carga)."""
    reais_brutas, diag_real = ler_jsonl_com_diagnostico(ARQUIVO_REAL)
    reais = [m for m in reais_brutas if m.get("origem") == "real"]
    manifesto = validar_manifesto(ARQUIVO_REAL)
    cobertura = maior_cobertura_de_coleta(reais)
    diagnostico = {
        "real": diag_real,
        "manifesto": manifesto,
        "medicoes_reais": len(reais),
        "servicos_na_maior_coleta": cobertura,
        "coleta_completa": cobertura >= len(SERVICOS),
        "avisos": [],
    }
    if diag_real["linhas_invalidas"]:
        diagnostico["avisos"].append(
            f"{diag_real['linhas_invalidas']} linha(s) inválida(s) no "
            "JSONL real foram ignoradas e contadas.")
    if manifesto["status"] == "divergente":
        diagnostico["avisos"].append(
            "Manifesto SHA-256 divergente: o histórico real não foi "
            "tratado como confiável nesta carga.")
    elif manifesto["status"] in ("ausente", "invalido") and reais:
        diagnostico["avisos"].append(
            f"Manifesto {manifesto['status']}: integridade do histórico "
            "real não pôde ser confirmada.")

    if diagnostico["coleta_completa"] and manifesto["status"] != "divergente":
        return reais, False, diagnostico

    exemplo, diag_exemplo = ler_jsonl_com_diagnostico(ARQUIVO_EXEMPLO)
    diagnostico["exemplo"] = diag_exemplo
    if diag_exemplo["linhas_invalidas"]:
        diagnostico["avisos"].append(
            f"{diag_exemplo['linhas_invalidas']} linha(s) inválida(s) no "
            "JSONL de exemplo foram ignoradas e contadas.")
    if exemplo:
        return exemplo, True, diagnostico
    # Sem exemplo utilizável, melhor mostrar o real com o aviso do que
    # um painel vazio fingindo que nada existe.
    return reais, False, diagnostico


def carregar() -> tuple[list[dict], bool]:
    """Compatibilidade: retorna (medições, usando_exemplo)."""
    medicoes, usando_exemplo, _ = carregar_com_diagnostico()
    return medicoes, usando_exemplo


def ultima_por_servico(medicoes: list[dict]) -> dict[str, dict]:
    ultimas: dict[str, dict] = {}
    for m in sorted(medicoes, key=lambda x: x["coletado_em"]):
        ultimas[m["servico_id"]] = m
    return ultimas
