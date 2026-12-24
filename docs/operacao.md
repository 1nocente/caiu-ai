# Operação (runbook)

## Rotina automática

- `coleta.yml`: agendado nominalmente a cada 30 min (GitHub pode
  atrasar/pular), sonda os 30 serviços e commita `data/tratado/`
  somente se algo mudou. Permissão mínima (`contents: write`),
  `concurrency` evita coletas sobrepostas. Antes de cada push faz
  `git pull --rebase origin main`, com até 3 tentativas e sem
  force-push; conflito real aborta o rebase e falha o workflow sem
  reescrever histórico.
- `testes.yml`: em push/PR para `main`, instala os três requirements
  e roda `python -m pytest -q` — o mesmo comando da verificação local.
- Dashboard: Streamlit Community Cloud a partir de `app.py`
  (pode hibernar após inatividade; plano gratuito pode mudar).

## Rodar localmente

```bash
pip install -r requirements.txt -r requirements-coleta.txt -r requirements-dev.txt
python scripts/coletar.py            # coleta real de todos os serviços
python scripts/coletar.py --servico gov-br --servico nubank
python -m pytest -q                  # testes
streamlit run app.py                 # dashboard local
```

## Sinais e o que fazer

| Sinal | Leitura provável | Ação |
| --- | --- | --- |
| 1 serviço `fora_do_ar` 1x | ruído ou queda curta | esperar a próxima coleta; incidente só abre com 2 falhas conclusivas sem resposta válida entre elas |
| Incidente aberto | endpoint indisponível de forma consistente | registrar, acompanhar recuperação; não afirmar causa interna do serviço |
| Serviço vira `bloqueado` | proteção anti-bot mudou, inclusive desafio com HTTP 200 | manter como bloqueado; nunca contornar; avaliar remover do catálogo |
| Vários serviços degradados juntos | possível causa comum ou problema da própria coleta | checar se a coleta rodou fora do Brasil e se há padrão por categoria antes de concluir |
| Coleta não commitou | sem mudança ou workflow falhou | ver aba Actions; rodar `workflow_dispatch` manual |
| Dashboard em modo exemplo | sem coleta real completa dos 30 serviços num mesmo lote, ou manifesto divergente | rodar uma coleta real completa; conferir aviso de integridade |
| Aviso de integridade dos dados | linha JSONL inválida contada ou manifesto SHA-256 divergente | inspecionar `data/tratado/`; não editar histórico sem regenerar manifesto pela coleta |
| Incidente sem recuperação confirmada | aberto sem resposta válida posterior | acompanhar próxima coleta; não fechar manualmente sem evidência |

## Retenção e tamanho do repositório

JSONL com retenção de 90 dias e teto de 120 mil linhas
(`src/caiu_ai/armazenamento.py`), manifesto com SHA-256 a cada
gravação e validado na carga do dashboard. Volume estimado se o
cron cumprir a cadência nominal: 30 serviços × 48 coletas/dia ≈
1.440 linhas/dia, com diff legível no Git; atrasos/lacunas reduzem
esse volume e a cobertura temporal.

## Alertas (futuro, fora do MVP)

Canal público (ex.: Telegram) só depois de o histórico provar que o
sinal é confiável: alertar apenas incidente confirmado (2+ falhas conclusivas),
com link para a linha do tempo e o aviso de que é medição de
endpoint público, não comunicado oficial do serviço.
