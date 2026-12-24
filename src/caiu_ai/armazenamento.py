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


def ler_jsonl_com_diagnostico(
        caminho: Path) -> tuple[list[dict], dict]:
    """Lê JSONL sem derrubar tudo por uma linha corrompida.

    Linhas vazias são ignoradas. JSON inválido ou JSON que não é um
    objeto é contado em ``linhas_invalidas`` (com até 20 números de
    linha para auditoria) e não entra nas medições.
    """
    diagnostico = {
        "arquivo": str(caminho),
        "arquivo_existe": caminho.exists(),
        "linhas_total": 0,
        "linhas_validas": 0,
        "linhas_invalidas": 0,
        "numeros_linhas_invalidas": [],
    }
    if not caminho.exists():
        return [], diagnostico
    linhas: list[dict] = []
    for numero, linha_bruta in enumerate(
            caminho.read_text(encoding="utf-8").splitlines(), start=1):
        linha = linha_bruta.strip()
        if not linha:
            continue
        diagnostico["linhas_total"] += 1
        try:
            registro = json.loads(linha)
        except json.JSONDecodeError:
            registro = None
        if not isinstance(registro, dict):
            diagnostico["linhas_invalidas"] += 1
            if len(diagnostico["numeros_linhas_invalidas"]) < 20:
                diagnostico["numeros_linhas_invalidas"].append(numero)
            continue
        linhas.append(registro)
    diagnostico["linhas_validas"] = len(linhas)
    return linhas, diagnostico


def ler_jsonl(caminho: Path) -> list[dict]:
    """Compatibilidade: só as medições válidas, sem diagnóstico."""
    linhas, _ = ler_jsonl_com_diagnostico(caminho)
    return linhas


def validar_manifesto(caminho: Path,
                      caminho_manifesto: Path | None = None) -> dict:
    """Valida SHA-256 e contagem do manifesto ao lado do JSONL.

    Retorna diagnóstico reportável em vez de levantar exceção:
    ``ok``, ``divergente``, ``ausente`` ou ``invalido``. Quem carrega
    decide como apresentar; dado divergente nunca deve ser tratado
    silenciosamente como confiável.
    """
    manifesto_path = caminho_manifesto or (caminho.parent / "manifesto.json")
    resultado = {
        "status": "ausente",
        "arquivo": str(caminho),
        "manifesto": str(manifesto_path),
        "sha256_esperado": None,
        "sha256_calculado": None,
        "linhas_esperadas": None,
        "linhas_contadas": None,
        "detalhe": "manifesto não encontrado",
    }
    if not caminho.exists():
        resultado["detalhe"] = "arquivo de medições não encontrado"
        return resultado
    conteudo = caminho.read_bytes()
    resultado["sha256_calculado"] = hashlib.sha256(conteudo).hexdigest()
    resultado["linhas_contadas"] = sum(
        1 for linha in conteudo.decode("utf-8", errors="replace").splitlines()
        if linha.strip())
    if not manifesto_path.exists():
        return resultado
    try:
        manifesto = json.loads(manifesto_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        resultado["status"] = "invalido"
        resultado["detalhe"] = f"manifesto ilegível: {type(exc).__name__}"
        return resultado
    if not isinstance(manifesto, dict):
        resultado["status"] = "invalido"
        resultado["detalhe"] = "manifesto não é um objeto JSON"
        return resultado
    resultado["sha256_esperado"] = manifesto.get("sha256")
    resultado["linhas_esperadas"] = manifesto.get("linhas")
    problemas = []
    if resultado["sha256_esperado"] != resultado["sha256_calculado"]:
        problemas.append("SHA-256 divergente")
    if (resultado["linhas_esperadas"] is not None
            and resultado["linhas_esperadas"] != resultado["linhas_contadas"]):
        problemas.append("contagem de linhas divergente")
    if manifesto.get("arquivo") not in (None, caminho.name):
        problemas.append("manifesto aponta para outro arquivo")
    if problemas:
        resultado["status"] = "divergente"
        resultado["detalhe"] = "; ".join(problemas)
    else:
        resultado["status"] = "ok"
        resultado["detalhe"] = "SHA-256 e contagem conferem"
    return resultado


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
    existentes, diagnostico = ler_jsonl_com_diagnostico(caminho)
    todas = aplicar_retencao(existentes + novas)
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
    if diagnostico["linhas_invalidas"]:
        # A próxima gravação normaliza o arquivo; a perda da linha
        # corrompida fica registrada no manifesto, não silenciosa.
        manifesto["linhas_invalidas_descartadas"] = diagnostico[
            "linhas_invalidas"]
    (caminho.parent / "manifesto.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return manifesto
