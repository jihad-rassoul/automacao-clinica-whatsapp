#!/usr/bin/env python3
"""
Automação de lembretes e confirmação de consultas para clínica.

Projeto de portfólio/demonstração: lê agendamentos fictícios de um
arquivo CSV ou JSON, decide quem deve receber lembrete, monta a
mensagem de WhatsApp pronta (link wa.me) e gera um relatório do dia.

IMPORTANTE: este script NÃO envia mensagem para ninguém. Ele só
prepara as mensagens e os links para a recepção revisar e clicar.
"""

from __future__ import annotations

import argparse
import csv
import logging
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote


# Status que ainda precisam de confirmação do paciente.
STATUS_PENDENTES = {"agendada", "pendente", "nao_confirmada", "não_confirmada"}

log = logging.getLogger(__name__)


@dataclass
class Agendamento:
    """Uma consulta da agenda da clínica."""

    paciente: str
    profissional: str
    especialidade: str
    data_hora: datetime
    telefone: str
    status: str

    @property
    def confirmada(self) -> bool:
        return self.status.strip().lower() == "confirmada"

    @property
    def pendente(self) -> bool:
        return self.status.strip().lower() in STATUS_PENDENTES


def _parse_data_hora(valor: str) -> datetime:
    """Aceita '2026-12-24 09:30' ou '2026-12-24T09:30'."""
    valor = valor.strip().replace("T", " ")
    return datetime.strptime(valor, "%Y-%m-%d %H:%M")


def carregar_agendamentos(caminho: Path) -> list[Agendamento]:
    """Lê agendamentos de um arquivo .csv ou .json."""
    if caminho.suffix.lower() == ".json":
        registros = json.loads(caminho.read_text(encoding="utf-8"))
    elif caminho.suffix.lower() == ".csv":
        with caminho.open(newline="", encoding="utf-8") as arquivo:
            registros = list(csv.DictReader(arquivo))
    else:
        raise ValueError("Formato não suportado: use um arquivo .csv ou .json")

    agendamentos = []
    for numero, registro in enumerate(registros, start=2):  # linha 1 = cabeçalho
        faltando = [c for c in ("paciente", "profissional", "data_hora", "telefone", "status")
                    if not str(registro.get(c) or "").strip()]
        if faltando:
            raise ValueError(f"linha {numero}: campos obrigatórios vazios: {', '.join(faltando)}")
        try:
            data_hora = _parse_data_hora(registro["data_hora"])
        except ValueError:
            raise ValueError(
                f"linha {numero}: data_hora inválida {registro['data_hora']!r} "
                "(esperado AAAA-MM-DD HH:MM)"
            ) from None
        agendamentos.append(
            Agendamento(
                paciente=registro["paciente"].strip(),
                profissional=registro["profissional"].strip(),
                especialidade=(registro.get("especialidade") or "").strip(),
                data_hora=data_hora,
                telefone=str(registro["telefone"]).strip(),
                status=registro["status"].strip(),
            )
        )
    log.info("%d agendamentos carregados de %s", len(agendamentos), caminho)
    # Agenda ordenada facilita o relatório e a detecção de conflitos.
    return sorted(agendamentos, key=lambda a: (a.data_hora, a.profissional))


def precisa_lembrete(agendamento: Agendamento, referencia: date) -> bool:
    """
    Regra principal: recebe lembrete quem tem consulta AMANHÃ
    (em relação à data de referência) e ainda NÃO confirmou.
    Consulta já confirmada não recebe lembrete de confirmação.
    """
    amanha = referencia + timedelta(days=1)
    return agendamento.data_hora.date() == amanha and agendamento.pendente


def vencidas_sem_confirmacao(
    agendamentos: list[Agendamento], referencia: date
) -> list[Agendamento]:
    """Consultas de hoje ou do passado que nunca foram confirmadas.

    São a lista de follow-up da recepção: ligar, remarcar ou liberar
    o horário para outro paciente.
    """
    return [
        a
        for a in agendamentos
        if a.data_hora.date() <= referencia and a.pendente
    ]


def detectar_conflitos(
    agendamentos: list[Agendamento], duracao_min: int = 30
) -> list[tuple[Agendamento, Agendamento]]:
    """
    Detecta dois pacientes marcados com o mesmo profissional em
    horários que se sobrepõem (considerando a duração da consulta).
    """
    por_profissional: dict[str, list[Agendamento]] = defaultdict(list)
    for agendamento in agendamentos:
        if agendamento.status.strip().lower() != "cancelada":
            por_profissional[agendamento.profissional].append(agendamento)

    conflitos = []
    for lista in por_profissional.values():
        lista.sort(key=lambda a: a.data_hora)
        for atual, proxima in zip(lista, lista[1:]):
            fim_atual = atual.data_hora + timedelta(minutes=duracao_min)
            if proxima.data_hora < fim_atual:
                conflitos.append((atual, proxima))
    return conflitos


def limpar_telefone(telefone: str) -> str:
    """Deixa só dígitos e garante o código do Brasil (55) no link."""
    digitos = re.sub(r"\D", "", telefone)
    if not digitos.startswith("55"):
        digitos = "55" + digitos
    return digitos


def montar_mensagem(agendamento: Agendamento, clinica: str = "Clínica Exemplo") -> str:
    """Mensagem personalizada de confirmação, curta e educada."""
    primeiro_nome = agendamento.paciente.split()[0]
    data = agendamento.data_hora.strftime("%d/%m/%Y")
    hora = agendamento.data_hora.strftime("%H:%M")
    especialidade = f" de {agendamento.especialidade}" if agendamento.especialidade else ""
    return (
        f"Olá, {primeiro_nome}! Aqui é da {clinica}. "
        f"Sua consulta{especialidade} com {agendamento.profissional} "
        f"está marcada para amanhã, {data}, às {hora}. "
        f"Você confirma presença? Responda SIM para confirmar "
        f"ou REMARCAR se precisar mudar o horário."
    )


def montar_link_whatsapp(agendamento: Agendamento, clinica: str = "Clínica Exemplo") -> str:
    """Link wa.me com a mensagem já preenchida (não envia nada)."""
    telefone = limpar_telefone(agendamento.telefone)
    mensagem = quote(montar_mensagem(agendamento, clinica))
    return f"https://wa.me/{telefone}?text={mensagem}"


def gerar_relatorio(
    agendamentos: list[Agendamento],
    referencia: date,
    clinica: str = "Clínica Exemplo",
) -> str:
    """Relatório resumido do dia em Markdown, pronto para a recepção."""
    vistos: set[tuple[str, str, datetime]] = set()
    lembretes = []
    for a in agendamentos:
        if not precisa_lembrete(a, referencia):
            continue
        chave = (limpar_telefone(a.telefone), a.profissional, a.data_hora)
        if chave in vistos:
            log.warning("lembrete duplicado ignorado: %s %s", a.paciente, a.data_hora)
            continue
        vistos.add(chave)
        lembretes.append(a)
    vencidas = vencidas_sem_confirmacao(agendamentos, referencia)
    conflitos = detectar_conflitos(agendamentos)
    confirmadas_amanha = [
        a
        for a in agendamentos
        if a.data_hora.date() == referencia + timedelta(days=1) and a.confirmada
    ]

    linhas = [
        f"# Relatório de confirmações — {clinica}",
        "",
        f"Data de referência: {referencia.strftime('%d/%m/%Y')} "
        f"(lembretes para {(referencia + timedelta(days=1)).strftime('%d/%m/%Y')})",
        "",
        "## Resumo",
        "",
        f"- Consultas amanhã já confirmadas: {len(confirmadas_amanha)}",
        f"- Lembretes para enviar hoje: {len(lembretes)}",
        f"- Vencidas sem confirmação (follow-up): {len(vencidas)}",
        f"- Conflitos de horário detectados: {len(conflitos)}",
        "",
        "## Lembretes de WhatsApp prontos para enviar",
        "",
    ]

    if lembretes:
        for a in lembretes:
            linhas.append(
                f"- **{a.paciente}** — {a.data_hora.strftime('%d/%m %H:%M')} "
                f"com {a.profissional}"
            )
            linhas.append(f"  - Mensagem: {montar_mensagem(a, clinica)}")
            linhas.append(f"  - Link: {montar_link_whatsapp(a, clinica)}")
    else:
        linhas.append("- Nenhum lembrete pendente. 🎉")

    linhas += ["", "## Follow-up: vencidas sem confirmação", ""]
    if vencidas:
        for a in vencidas:
            linhas.append(
                f"- **{a.paciente}** — era {a.data_hora.strftime('%d/%m/%Y %H:%M')} "
                f"com {a.profissional} (status: {a.status})"
            )
    else:
        linhas.append("- Nenhuma consulta vencida sem confirmação.")

    linhas += ["", "## Conflitos de horário", ""]
    if conflitos:
        for atual, proxima in conflitos:
            linhas.append(
                f"- ⚠️ {atual.profissional}: **{atual.paciente}** às "
                f"{atual.data_hora.strftime('%d/%m %H:%M')} sobrepõe "
                f"**{proxima.paciente}** às {proxima.data_hora.strftime('%H:%M')}"
            )
    else:
        linhas.append("- Nenhum conflito de horário.")

    linhas.append("")
    return "\n".join(linhas)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gera lembretes de confirmação de consultas e relatório do dia."
    )
    parser.add_argument(
        "entrada",
        type=Path,
        help="Arquivo de agendamentos (.csv ou .json)",
    )
    parser.add_argument(
        "--data",
        help="Data de referência no formato AAAA-MM-DD (padrão: hoje)",
    )
    parser.add_argument(
        "--clinica",
        default="Clínica Exemplo",
        help="Nome da clínica usado nas mensagens",
    )
    parser.add_argument(
        "--saida",
        type=Path,
        help="Salvar o relatório neste arquivo (padrão: imprimir na tela)",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s", stream=sys.stderr)

    referencia = (
        datetime.strptime(args.data, "%Y-%m-%d").date() if args.data else date.today()
    )

    try:
        agendamentos = carregar_agendamentos(args.entrada)
    except (OSError, ValueError, KeyError) as erro:
        print(f"Erro ao ler {args.entrada}: {erro}", file=sys.stderr)
        return 1

    relatorio = gerar_relatorio(agendamentos, referencia, args.clinica)

    if args.saida:
        args.saida.write_text(relatorio, encoding="utf-8")
        print(f"Relatório salvo em {args.saida}")
    else:
        print(relatorio)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
