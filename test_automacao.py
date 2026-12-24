"""Testes da automação de lembretes de clínica (dados 100% fictícios)."""

import unittest
from datetime import date, datetime
from pathlib import Path

from automacao import (
    Agendamento,
    carregar_agendamentos,
    detectar_conflitos,
    gerar_relatorio,
    montar_link_whatsapp,
    montar_mensagem,
    precisa_lembrete,
    vencidas_sem_confirmacao,
)

REFERENCIA = date(2026, 12, 23)  # "hoje" nos testes; lembrete é para 24/12


def consulta(paciente="Maria Silva", hora="09:00", status="agendada",
             profissional="Dra. Ana Souza", dia=24):
    return Agendamento(
        paciente=paciente,
        profissional=profissional,
        especialidade="Odontologia",
        data_hora=datetime(2026, 12, dia, int(hora[:2]), int(hora[3:])),
        telefone="11999990001",
        status=status,
    )


class TestLembrete(unittest.TestCase):
    def test_consulta_amanha_sem_confirmar_recebe_lembrete(self):
        self.assertTrue(precisa_lembrete(consulta(), REFERENCIA))

    def test_consulta_confirmada_nao_recebe_lembrete(self):
        self.assertFalse(
            precisa_lembrete(consulta(status="confirmada"), REFERENCIA)
        )

    def test_consulta_de_outro_dia_nao_recebe_lembrete(self):
        self.assertFalse(precisa_lembrete(consulta(dia=26), REFERENCIA))

    def test_consulta_cancelada_nao_recebe_lembrete(self):
        self.assertFalse(
            precisa_lembrete(consulta(status="cancelada"), REFERENCIA)
        )


class TestConflitos(unittest.TestCase):
    def test_detecta_sobreposicao_do_mesmo_profissional(self):
        agenda = [
            consulta(paciente="Maria Silva", hora="09:00"),
            consulta(paciente="João Santos", hora="09:15"),
        ]
        conflitos = detectar_conflitos(agenda, duracao_min=30)
        self.assertEqual(len(conflitos), 1)

    def test_sem_conflito_quando_horarios_separados(self):
        agenda = [
            consulta(paciente="Maria Silva", hora="09:00"),
            consulta(paciente="João Santos", hora="09:30"),
        ]
        self.assertEqual(detectar_conflitos(agenda, duracao_min=30), [])

    def test_profissionais_diferentes_nao_conflitam(self):
        agenda = [
            consulta(paciente="Maria Silva", hora="09:00"),
            consulta(paciente="João Santos", hora="09:15",
                     profissional="Dr. Bruno Lima"),
        ]
        self.assertEqual(detectar_conflitos(agenda), [])


class TestMensagem(unittest.TestCase):
    def test_mensagem_personalizada_com_nome_data_e_hora(self):
        mensagem = montar_mensagem(consulta(), clinica="Clínica Exemplo")
        self.assertIn("Olá, Maria!", mensagem)
        self.assertIn("24/12/2026", mensagem)
        self.assertIn("09:00", mensagem)
        self.assertIn("Dra. Ana Souza", mensagem)

    def test_link_whatsapp_com_telefone_e_texto_codificado(self):
        link = montar_link_whatsapp(consulta())
        self.assertTrue(link.startswith("https://wa.me/5511999990001?text="))
        self.assertIn("Ol%C3%A1", link)  # "Olá" codificado na URL


class TestRelatorio(unittest.TestCase):
    def test_vencidas_sem_confirmacao_para_followup(self):
        agenda = [
            consulta(paciente="Luciana Alves", dia=23),
            consulta(paciente="Carla Oliveira", dia=23, status="confirmada"),
            consulta(paciente="Maria Silva", dia=24),
        ]
        vencidas = vencidas_sem_confirmacao(agenda, REFERENCIA)
        self.assertEqual([a.paciente for a in vencidas], ["Luciana Alves"])

    def test_carrega_csv_de_exemplo_e_gera_relatorio(self):
        caminho = Path(__file__).parent / "agendamentos-exemplo.csv"
        agenda = carregar_agendamentos(caminho)
        self.assertEqual(len(agenda), 8)

        relatorio = gerar_relatorio(agenda, REFERENCIA)
        # Maria, João e Pedro têm consulta amanhã sem confirmar.
        self.assertIn("Lembretes para enviar hoje: 3", relatorio)
        # Carla já confirmou: não entra nos lembretes.
        self.assertIn("Consultas amanhã já confirmadas: 1", relatorio)
        # Maria 09:00 x João 09:15 com a mesma profissional = conflito.
        self.assertIn("Conflitos de horário detectados: 1", relatorio)
        # Luciana (hoje) e Rafael (ontem) vencidas sem confirmação.
        self.assertIn("Vencidas sem confirmação (follow-up): 2", relatorio)


if __name__ == "__main__":
    unittest.main()


class TestRobustez(unittest.TestCase):
    def test_lembrete_duplicado_na_planilha_gera_uma_mensagem(self):
        # Mesma consulta exportada 2x não pode virar 2 WhatsApps pro paciente.
        duplicada = consulta()
        relatorio = gerar_relatorio([duplicada, consulta()], REFERENCIA)
        self.assertIn("Lembretes para enviar hoje: 1", relatorio)

    def test_csv_com_campo_vazio_aponta_a_linha(self):
        import tempfile
        csv_ruim = ("paciente,profissional,especialidade,data_hora,telefone,status\n"
                    "Maria Silva,Dra. Ana,Odonto,2026-12-24 09:00,,agendada\n")
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write(csv_ruim)
            caminho = Path(f.name)
        with self.assertRaises(ValueError) as ctx:
            carregar_agendamentos(caminho)
        self.assertIn("linha 2", str(ctx.exception))
        self.assertIn("telefone", str(ctx.exception))

    def test_csv_com_data_invalida_aponta_a_linha(self):
        import tempfile
        csv_ruim = ("paciente,profissional,especialidade,data_hora,telefone,status\n"
                    "Maria Silva,Dra. Ana,Odonto,24/12/2026 09:00,11999990001,agendada\n")
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write(csv_ruim)
            caminho = Path(f.name)
        with self.assertRaises(ValueError) as ctx:
            carregar_agendamentos(caminho)
        self.assertIn("linha 2", str(ctx.exception))
