# Automação de Lembretes de Clínica no WhatsApp (Python)

> Projeto de portfólio/demonstração, com dados 100% fictícios.
> Ele **não envia mensagens sozinho** — prepara as mensagens e os
> links para a recepção revisar e enviar com um clique.

## O problema

Clínica perde dinheiro com **falta de paciente (no-show)**: o horário
fica vago, o profissional fica parado e ninguém avisa. Confirmar a
consulta do dia seguinte no WhatsApp resolve boa parte disso — mas
fazer isso na mão, paciente por paciente, toma tempo da recepção e
sempre escapa alguém.

## Como funciona

A automação lê a agenda (CSV ou JSON) e, para a data de referência:

1. **Decide quem recebe lembrete** — consulta de amanhã que ainda não
   foi confirmada. Quem já confirmou não é incomodado de novo.
2. **Monta a mensagem personalizada** de WhatsApp (nome, especialidade,
   profissional, data e hora) e o link `wa.me` pronto para clicar.
3. **Detecta conflitos de horário** — dois pacientes com o mesmo
   profissional em horários sobrepostos.
4. **Lista as vencidas sem confirmação** — consultas passadas que
   nunca confirmaram, para a recepção fazer follow-up/remarcar.
5. **Gera o relatório do dia** em Markdown, resumido e direto.

## Como rodar

Requer apenas Python 3.10+ (zero dependências externas).

```bash
# Relatório na tela, usando a data de referência de exemplo
python3 automacao.py agendamentos-exemplo.csv --data 2026-12-23

# Com o nome da clínica e salvando o relatório em arquivo
python3 automacao.py agendamentos-exemplo.csv \
  --data 2026-12-23 \
  --clinica "Clínica Exemplo" \
  --saida relatorio.md

# Sem --data, usa o dia de hoje
python3 automacao.py agendamentos-exemplo.csv
```

### Formato da agenda

CSV (ou JSON com os mesmos campos):

```csv
paciente,profissional,especialidade,data_hora,telefone,status
Maria Silva (fictícia),Dra. Ana Souza,Odontologia,2026-12-24 09:00,11999990001,agendada
Carla Oliveira (fictícia),Dr. Bruno Lima,Clínica Geral,2026-12-24 10:30,11999990003,confirmada
```

Status reconhecidos: `agendada`, `pendente` e `nao_confirmada`
(precisam de lembrete), `confirmada` e `cancelada` (não recebem).

## Exemplo de saída

```
# Relatório de confirmações — Clínica Exemplo

Data de referência: 23/12/2026 (lembretes para 24/12/2026)

## Resumo

- Consultas amanhã já confirmadas: 1
- Lembretes para enviar hoje: 3
- Vencidas sem confirmação (follow-up): 2
- Conflitos de horário detectados: 1

## Lembretes de WhatsApp prontos para enviar

- Maria Silva (fictícia) — 24/12 09:00 com Dra. Ana Souza
  - Mensagem: Olá, Maria! Aqui é da Clínica Exemplo. Sua consulta de
    Odontologia com Dra. Ana Souza está marcada para amanhã,
    24/12/2026, às 09:00. Você confirma presença? Responda SIM para
    confirmar ou REMARCAR se precisar mudar o horário.
  - Link: https://wa.me/5511999990001?text=Ol%C3%A1%2C%20Maria!...
```

## Testes

```bash
python3 -m unittest -v
```

11 testes cobrindo: quem recebe lembrete, consulta confirmada não
recebe, conflito de horário (mesmo profissional x profissionais
diferentes), montagem da mensagem e do link `wa.me`, follow-up de
vencidas e o relatório completo a partir do CSV de exemplo.

## Estrutura

```
automacao-clinica-whatsapp/
├── automacao.py               # CLI + regras da automação
├── agendamentos-exemplo.csv   # agenda fictícia de exemplo
├── test_automacao.py          # testes (unittest)
└── README.md
```

## Tecnologias

- Python 3 (biblioteca padrão apenas: `argparse`, `csv`, `json`,
  `dataclasses`, `datetime`, `urllib`)
- Markdown para o relatório
- Links `wa.me` do WhatsApp

## O que este projeto demonstra

- Automação de um processo real de clínica (confirmação de consultas)
- Regras de negócio claras e testadas (lembrete, conflito, follow-up)
- Leitura de dados em CSV/JSON e geração de relatório
- CLI com argumentos, código limpo e comentado
- Pensamento de integração: entrada de dados → regra → saída pronta
  para o canal de comunicação

## Próximos passos possíveis

- Enviar pela **API oficial do WhatsApp Business**, com templates
  aprovados, em vez de link manual
- **Webhook de confirmação**: paciente responde "SIM" e o status da
  consulta atualiza sozinho na agenda
- Ler a agenda direto do sistema da clínica (API/planilha online)
- Rodar todo dia em horário fixo (cron/agendador) e entregar o
  relatório no e-mail da recepção

---

Feito por **Jihad Rassoul** — Analista de Integração (APIs REST,
webhooks, automação e Python).
