# ==========================================================
# ARQUIVO: sistema_logs.py
# Propósito: Gerenciar logs detalhados e o Log Master em CSV
# ==========================================================

import os
import logging
import csv
from datetime import datetime

DIR_LOGS = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque\Logs"

# Garante que a pasta existe
if not os.path.exists(DIR_LOGS):
    os.makedirs(DIR_LOGS)

# 1. Configuração do Log Detalhado (Formato Padrão de Sistemas Modernos)
ARQUIVO_DETALHES = os.path.join(DIR_LOGS, "detalhes_execucao.log")
logging.basicConfig(
    filename=ARQUIVO_DETALHES,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%d/%m/%Y %H:%M:%S"
)

def registrar_log_detalhado(mensagem, nivel="INFO"):
    """Grava o passo a passo da automação no arquivo .log"""
    # Removemos emojis do log de texto para manter a compatibilidade
    msg_limpa = mensagem.replace("✅", "").replace("❌", "").replace("->", "").replace("🚀", "").strip()
    
    if msg_limpa: # Não grava linhas vazias
        if nivel == "ERROR":
            logging.error(msg_limpa)
        else:
            logging.info(msg_limpa)

def registrar_resumo_execucao(arquivo_base, inicio, fim, status, detalhes_erro=""):
    """Grava o Log Master no CSV para controle de painéis e gestão"""
    arquivo_csv = os.path.join(DIR_LOGS, "resumo_execucoes.csv")
    cabecalho_existe = os.path.exists(arquivo_csv)

    # Usa delimitador ';' para abrir perfeitamente no Excel em PT-BR
    with open(arquivo_csv, mode="a", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        
        if not cabecalho_existe:
            writer.writerow(["Data", "Hora_Inicio", "Hora_Fim", "Arquivo_Base", "Tempo_Total(s)", "Status", "Detalhes_Erro"])
            
        tempo_total = round((fim - inicio).total_seconds(), 2)
        data_exec = inicio.strftime("%d/%m/%Y")
        hora_inicio = inicio.strftime("%H:%M:%S")
        hora_fim = fim.strftime("%H:%M:%S")
        
        writer.writerow([data_exec, hora_inicio, hora_fim, arquivo_base, tempo_total, status, detalhes_erro])