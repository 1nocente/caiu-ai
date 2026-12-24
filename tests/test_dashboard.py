"""Smoke tests do dashboard real: navegação sem regressões de execução."""
import os
from pathlib import Path

# Testes não sondam a internet de verdade: desligam a verificação ao vivo.
os.environ["CAIU_AI_AO_VIVO"] = "0"

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.mark.parametrize("pagina", [
    "Visão geral (wallboard)", "Serviços", "Incidentes",
    "Ranking de confiabilidade", "Visualização premium",
    "Metodologia e fontes",
])
def test_paginas_do_dashboard_sem_excecao(pagina):
    app = AppTest.from_file(str(APP)).run(timeout=30)
    app.radio[0].set_value(pagina).run(timeout=30)
    assert not app.exception


def test_busca_do_dashboard_sem_excecao():
    app = AppTest.from_file(str(APP)).run(timeout=30)
    app.text_input[0].set_value("Nubank").run(timeout=30)
    assert not app.exception
    assert any("Nubank" in m.value
               for m in app.markdown)
