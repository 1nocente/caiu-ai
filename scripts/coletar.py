"""Coleta real: sonda todos os serviços e grava em data/tratado/.

Uso: python scripts/coletar.py [--servico ID ...]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from caiu_ai.armazenamento import gravar  # noqa: E402
from caiu_ai.catalogo import POR_ID, SERVICOS  # noqa: E402
from caiu_ai.probe import sondar_todos  # noqa: E402

DESTINO = Path(__file__).resolve().parents[1] / "data" / "tratado" / "medicoes.jsonl"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--servico", action="append", default=[],
                        help="id do serviço (repetível); padrão: todos")
    args = parser.parse_args()
    servicos = ([POR_ID[s] for s in args.servico] if args.servico
                else list(SERVICOS))
    medicoes = sondar_todos(servicos)
    for m in medicoes:
        lat = f"{m.latencia_ms:.0f} ms" if m.latencia_ms is not None else "-"
        print(f"{m.servico_id:20s} {m.status:12s} {lat:>9s}  {m.motivo}")
    manifesto = gravar(DESTINO, [m.para_dict() for m in medicoes])
    print(f"\n{len(medicoes)} medições gravadas; total no arquivo: "
          f"{manifesto['linhas']} (sha256 {manifesto['sha256'][:12]}…)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
