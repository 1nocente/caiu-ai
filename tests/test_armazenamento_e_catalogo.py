import json
from datetime import datetime, timezone

from caiu_ai.armazenamento import aplicar_retencao, gravar, ler_jsonl
from caiu_ai.catalogo import CATEGORIAS, POR_ID, SERVICOS
from caiu_ai.dados import carregar, ultima_por_servico


def test_catalogo_consistente_e_https():
    ids = [s.id for s in SERVICOS]
    assert len(ids) == len(set(ids)) >= 25
    assert set(POR_ID) == set(ids)
    for s in SERVICOS:
        assert s.url.startswith("https://")
        assert s.categoria in CATEGORIAS
        assert s.nome and s.descricao
    # Categorias prometidas no conceito
    assert {"Governo", "Bancos e Pix", "Operadoras", "Streaming",
            "E-commerce", "Comunicação"} <= set(CATEGORIAS)


def test_retencao_por_idade_e_teto():
    agora = datetime(2026, 12, 22, tzinfo=timezone.utc)
    ms = [{"coletado_em": "2026-01-01T00:00:00+00:00"},
          {"coletado_em": "2026-12-22T00:00:00+00:00"},
          {"coletado_em": "lixo"}]
    assert len(aplicar_retencao(ms, agora=agora, dias=90)) == 1
    muitas = [{"coletado_em": f"2026-12-22T00:{i:02d}:00+00:00"}
              for i in range(10)]
    assert len(aplicar_retencao(muitas, agora=agora, max_linhas=3)) == 3


def test_gravar_e_ler_com_manifesto(tmp_path):
    destino = tmp_path / "medicoes.jsonl"
    nova = {"servico_id": "a", "status": "operacional",
            "coletado_em": datetime.now(timezone.utc).isoformat(),
            "origem": "real"}
    manifesto = gravar(destino, [nova])
    assert manifesto["linhas"] == 1 and len(manifesto["sha256"]) == 64
    assert ler_jsonl(destino)[0]["servico_id"] == "a"
    assert json.loads((tmp_path / "manifesto.json").read_text())["linhas"] == 1
    assert ler_jsonl(tmp_path / "nao-existe.jsonl") == []


def test_dashboard_carrega_dados_rotulados():
    medicoes, usando_exemplo = carregar()
    assert medicoes, "dashboard precisa abrir com dado real ou exemplo"
    origens = {m["origem"] for m in medicoes}
    assert origens == ({"exemplo"} if usando_exemplo else {"real"})
    ultimas = ultima_por_servico(medicoes)
    assert set(ultimas) <= set(POR_ID)
