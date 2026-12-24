# Decisões

Registro curto das escolhas e do porquê — para quem for auditar,
entrevistar ou continuar o projeto.

1. **Medição técnica, não reclamação.** O diferencial contra
   agregadores de reclamação é sondar o endpoint e mostrar latência,
   status e histórico com método aberto.
2. **Bloqueio não é queda.** HTTP 401/403/429 ou desafio anti-bot com
   HTTP 200 vira `bloqueado`, sai do denominador da disponibilidade e
   nunca é contornado. Erro ambíguo do coletor vira `desconhecido`.
   Na primeira coleta real, 6 de 30 serviços bloquearam a sondagem
   identificada — esconder isso seria maquiar o painel.
3. **Cadência nominal de 30 min.** Equilíbrio entre detectar queda
   em tempo útil, respeitar os serviços sondados (1 requisição leve
   por coleta) e caber no GitHub Actions gratuito. O cron pode
   atrasar/pular; gaps viram tempo não observado na métrica temporal.
4. **JSONL versionado, não banco nem Parquet.** Volume pequeno,
   diff legível no Git, zero dependência pesada na coleta, auditoria
   com editor de texto. Retenção de 90 dias + teto de linhas +
   manifesto com hash controlam o crescimento.
5. **Baseline por serviço (mediana/MAD).** Como a coleta roda fora
   do Brasil, latência absoluta não representa o usuário brasileiro;
   o baseline é diagnóstico contra o próprio histórico, com pisos
   para não transformar fração de milissegundo em anomalia.
6. **Incidente exige 2 falhas conclusivas.** Evita transformar ruído
   da própria coleta em "queda" pública; medições inconclusivas não
   abrem, não fecham e não resetam a sequência. Aberto sem resposta
   válida posterior é "sem recuperação confirmada", nunca fechado
   automaticamente.
7. **Correlação só como hipótese.** Serviços afetados são agrupados
   pelo `coleta_id` do lote (janela curta para histórico legado) e a
   simultaneidade por categoria é exibida rotulada; provedor de
   nuvem/CDN não é afirmado sem evidência.
8. **Exemplo sintético rotulado e separado.** `data/exemplo/` nunca
   se mistura ao dado real; o dashboard avisa quando está em modo
   exemplo e só troca após coleta real completa dos 30 serviços num
   mesmo lote, com manifesto íntegro.
11. **SLO temporal com cobertura.** Disponibilidade principal é
    janela deslizante de 30 dias ponderada pelo tempo conclusivo
    observado, teto de 45 min por medição e cobertura explícita;
    abaixo de 80% é provisória. Amostras são métrica secundária.
12. **Integridade reportável.** SHA-256 do manifesto é validado na
    carga e linha JSONL corrompida é contada/ignorada com aviso, em
    vez de derrubar o painel ou esconder a divergência.
9. **Python + Streamlit + GitHub Actions.** Mesma stack gratuita do
   Pulso El Niño: custo zero, sem cartão, código e dados no mesmo
   repositório público, em português.
10. **Sem alerta no MVP.** Alertar antes de provar confiabilidade do
    sinal gera fadiga de alerta — exatamente o que um NOC deve evitar.
