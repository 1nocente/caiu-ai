"""Robustez de carga, modo exemplo e workflow de coleta."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from caiu_ai import dados
from caiu_ai.armazenamento import (
    ler_jsonl_com_diagnostico,
    validar_manifesto,
)
from caiu_ai.catalogo import SERVICOS

RAIZ = Path(__file__).resolve().parents[1]


def _escrever_jsonl(caminho: Path, registros: list[dict], *,
                    manifesto: bool = True, linhas_extras: list[str] | None = None):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    linhas = [json.dumps(r, ensure_ascii=False) for r in registros]
    linhas.extend(linhas_extras or [])
    conteudo = "\n".join(linhas) + "\n"
    caminho.write_text(conteudo, encoding="utf-8")
    if manifesto:
        (caminho.parent / "manifesto.json").write_text(json.dumps({
            "arquivo": caminho.name,
            "linhas": len(linhas),
            "sha256": hashlib.sha256(conteudo.encode()).hexdigest(),
        }), encoding="utf-8")


def _medicao(servico_id: str, quando: datetime, coleta_id: str | None):
    return {
        "servico_id": servico_id,
        "status": "operacional",
        "latencia_ms": 100,
        "coletado_em": quando.isoformat(timespec="seconds"),
        "motivo": "HTTP 200",
        "origem": "real",
        "coleta_id": coleta_id,
    }


def _preparar_carga(tmp_path, monkeypatch, reais, **kwargs):
    real = tmp_path / "tratado" / "medicoes.jsonl"
    exemplo = tmp_path / "exemplo" / "medicoes_exemplo.jsonl"
    _escrever_jsonl(real, reais, **kwargs)
    _escrever_jsonl(exemplo, [{
        "servico_id": SERVICOS[0].id,
        "status": "operacional",
        "coletado_em": datetime.now(timezone.utc).isoformat(),
        "origem": "exemplo",
    }])
    monkeypatch.setattr(dados, "ARQUIVO_REAL", real)
    monkeypatch.setattr(dados, "ARQUIVO_EXEMPLO", exemplo)
    return real


def test_jsonl_corrompido_e_contado_sem_derrubar_carga(tmp_path):
    caminho = tmp_path / "medicoes.jsonl"
    _escrever_jsonl(
        caminho,
        [{"servico_id": "a"}],
        linhas_extras=["{quebrado", '["não", "é", "objeto"]', ""],
    )
    linhas, diagnostico = ler_jsonl_com_diagnostico(caminho)
    assert linhas == [{"servico_id": "a"}]
    assert diagnostico["linhas_total"] == 3
    assert diagnostico["linhas_validas"] == 1
    assert diagnostico["linhas_invalidas"] == 2
    assert diagnostico["numeros_linhas_invalidas"] == [2, 3]


def test_manifesto_ok_divergente_ausente_e_invalido(tmp_path):
    caminho = tmp_path / "medicoes.jsonl"
    _escrever_jsonl(caminho, [{"servico_id": "a"}])
    assert validar_manifesto(caminho)["status"] == "ok"

    caminho.write_text('{"servico_id": "adulterado"}\n', encoding="utf-8")
    divergente = validar_manifesto(caminho)
    assert divergente["status"] == "divergente"
    assert "SHA-256" in divergente["detalhe"]

    (tmp_path / "manifesto.json").unlink()
    assert validar_manifesto(caminho)["status"] == "ausente"
    (tmp_path / "manifesto.json").write_text("{quebrado", encoding="utf-8")
    assert validar_manifesto(caminho)["status"] == "invalido"


def test_modo_exemplo_exige_coleta_completa_num_mesmo_lote(
        tmp_path, monkeypatch):
    agora = datetime.now(timezone.utc)
    espalhadas = [
        _medicao(servico.id, agora + timedelta(minutes=i), f"lote-{i}")
        for i, servico in enumerate(SERVICOS)
    ]
    _preparar_carga(tmp_path, monkeypatch, espalhadas)
    medicoes, usando_exemplo, diagnostico = dados.carregar_com_diagnostico()
    assert usando_exemplo is True
    assert medicoes[0]["origem"] == "exemplo"
    assert diagnostico["coleta_completa"] is False
    assert diagnostico["servicos_na_maior_coleta"] == 1

    completas = [
        _medicao(servico.id, agora + timedelta(seconds=i), "lote-completo")
        for i, servico in enumerate(SERVICOS)
    ]
    _preparar_carga(tmp_path, monkeypatch, completas)
    medicoes, usando_exemplo, diagnostico = dados.carregar_com_diagnostico()
    assert usando_exemplo is False
    assert len(medicoes) == len(SERVICOS) == 30
    assert diagnostico["coleta_completa"] is True


def test_modo_exemplo_aceita_janela_legada_curta(tmp_path, monkeypatch):
    agora = datetime.now(timezone.utc)
    legado = [
        _medicao(servico.id, agora + timedelta(seconds=i), None)
        for i, servico in enumerate(SERVICOS)
    ]
    _preparar_carga(tmp_path, monkeypatch, legado)
    _, usando_exemplo, diagnostico = dados.carregar_com_diagnostico()
    assert usando_exemplo is False
    assert diagnostico["servicos_na_maior_coleta"] == 30


def test_manifesto_divergente_nao_apresenta_real_como_confiavel(
        tmp_path, monkeypatch):
    agora = datetime.now(timezone.utc)
    completas = [
        _medicao(servico.id, agora, "lote-completo") for servico in SERVICOS
    ]
    real = _preparar_carga(tmp_path, monkeypatch, completas)
    real.write_text(
        real.read_text(encoding="utf-8") + '{"origem": "real"}\n',
        encoding="utf-8")
    medicoes, usando_exemplo, diagnostico = dados.carregar_com_diagnostico()
    assert usando_exemplo is True
    assert medicoes[0]["origem"] == "exemplo"
    assert diagnostico["manifesto"]["status"] == "divergente"
    assert any("Manifesto SHA-256 divergente" in aviso
               for aviso in diagnostico["avisos"])


def test_linha_corrompida_real_gera_aviso_e_nao_derruba(
        tmp_path, monkeypatch):
    agora = datetime.now(timezone.utc)
    completas = [
        _medicao(servico.id, agora, "lote-completo") for servico in SERVICOS
    ]
    _preparar_carga(
        tmp_path, monkeypatch, completas, linhas_extras=["{quebrado"])
    medicoes, usando_exemplo, diagnostico = dados.carregar_com_diagnostico()
    assert usando_exemplo is False
    assert len(medicoes) == 30
    assert diagnostico["real"]["linhas_invalidas"] == 1
    assert any("linha(s) inválida(s)" in aviso
               for aviso in diagnostico["avisos"])


def test_workflow_coleta_rebaseia_antes_do_push_sem_force():
    workflow = (RAIZ / ".github" / "workflows" / "coleta.yml").read_text(
        encoding="utf-8")
    assert "\t" not in workflow
    assert "fetch-depth: 0" in workflow
    assert "git pull --rebase origin main" in workflow
    assert workflow.index("git pull --rebase origin main") < workflow.index(
        "git push origin HEAD:main")
    assert "--force" not in workflow
    assert "for tentativa in 1 2 3" in workflow
    assert "git rebase --abort" in workflow


def test_contrato_ao_vivo_cache_cooldown_e_concorrencia():
    app = (RAIZ / "app.py").read_text(encoding="utf-8")
    assert "@st.cache_data(ttl=300" in app
    assert "timeout_s=(2, 4), concorrencia=6" in app
    assert "segundos_para_atualizar" in app
    assert 'os.getenv("CAIU_AI_AO_VIVO", "1") != "0"' in app
