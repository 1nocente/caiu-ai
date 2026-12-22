"""Armazenamento versionável em JSONL com retenção e manifesto.

Por que JSONL (e não Parquet) aqui: o volume é pequeno (dezenas de
serviços a cada 30 min), JSONL gera diff legível no Git, dispensa
dependência pesada na coleta e qualquer pessoa audita com um editor
de texto. Retenção limita o crescimento do repositório.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

RETENCAO_DIAS = 90
MAX_LINHAS = 120_000  # teto duro: ~30 serviços x 48/dia x 83 dias


def ler_jsonl(caminho: Path) -> list[dict]:
    if not caminho.exists():
        return []
    linhas = []
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha:
            linhas.append(json.loads(linha))
    return linhas


def aplicar_retencao(medicoes: list[dict], agora: datetime | None = None,
                     dias: int = RETENCAO_DIAS,
                     max_linhas: int = MAX_LINHAS) -> list[dict]:
    agora = agora or datetime.now(timezone.utc)
    corte = agora - timedelta(days=dias)
    mantidas = []
    for m in medicoes:
        try:
            quando = datetime.fromisoformat(m["coletado_em"])
        except (KeyError, ValueError):
            continue
        if quando.tzinfo is None:
            quando = quando.replace(tzinfo=timezone.utc)
        if quando >= corte:
            mantidas.append(m)
    mantidas.sort(key=lambda m: m["coletado_em"])
    return mantidas[-max_linhas:]


def gravar(caminho: Path, novas: list[dict]) -> dict:
    """Acrescenta medições, aplica retenção e grava manifesto com hash."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    todas = aplicar_retencao(ler_jsonl(caminho) + novas)
    texto = "".join(json.dumps(m, ensure_ascii=False, sort_keys=True) + "\n"
                    for m in todas)
    caminho.write_text(texto, encoding="utf-8")
    manifesto = {
        "arquivo": caminho.name,
        "linhas": len(todas),
        "sha256": hashlib.sha256(texto.encode("utf-8")).hexdigest(),
        "atualizado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "retencao_dias": RETENCAO_DIAS,
    }
    (caminho.parent / "manifesto.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return manifesto
