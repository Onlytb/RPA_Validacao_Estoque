# ==========================================================
# ARQUIVO: main_orquestrador.py
# Propósito: Script principal que orquestra todos os robôs em paralelo (Multithreading)
# ==========================================================

import os
import time
import threading
from playwright.sync_api import sync_playwright
import sap_infra

# IMPORTAÇÃO DOS ROBÔS
import robo_ordem_entrega
import robo_estoque_fisico
import robo_posicao_picking
import robo_validacao_packspec

DIR_SALVAR = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque"

def run_ordem_entrega(caminho_excel, log_callback, errors_list):
    from shared_lock import evento_atendimento_pronto, status_ordem_entrega
    try:
        log_callback("[Ordem Entrega] 🚀 Iniciando Robô...")
        with sync_playwright() as p:
            context = sap_infra.iniciar_navegador(p, sufixo_perfil="entrega")
            page = context.pages[0] if context.pages else context.new_page()
            log_callback("[Ordem Entrega] 🔑 Realizando login e acessando Monitor...")
            app_frame = sap_infra.acessar_monitor_estoque(page)
            log_callback("[Ordem Entrega] ▶️ Executando extração de atendimento...")
            robo_ordem_entrega.executar(page, app_frame, caminho_excel, lambda msg: log_callback(f"[Ordem Entrega] {msg}"))
            log_callback("[Ordem Entrega] ✅ Extração de atendimento concluída!")
            context.close()
            
            # Sinaliza conclusão bem-sucedida para as demais threads
            status_ordem_entrega["concluido"] = True
            status_ordem_entrega["sucesso"] = True
            evento_atendimento_pronto.set()
    except Exception as e:
        log_callback(f"[Ordem Entrega] ❌ Erro: {e}")
        errors_list.append(f"Ordem Entrega: {e}")
        
        # Sinaliza falha para as demais threads abortarem imediatamente
        status_ordem_entrega["concluido"] = True
        status_ordem_entrega["sucesso"] = False
        status_ordem_entrega["erro"] = str(e)
        evento_atendimento_pronto.set()

def run_estoque_fisico(log_callback, errors_list):
    try:
        log_callback("[Estoque Físico] 🚀 Iniciando Robô...")
        with sync_playwright() as p:
            context = sap_infra.iniciar_navegador(p, sufixo_perfil="estoque")
            page = context.pages[0] if context.pages else context.new_page()
            log_callback("[Estoque Físico] 🔑 Realizando login e acessando Monitor...")
            app_frame = sap_infra.acessar_monitor_estoque(page)
            log_callback("[Estoque Físico] ▶️ Executando extração de estoque...")
            robo_estoque_fisico.executar(page, app_frame, lambda msg: log_callback(f"[Estoque Físico] {msg}"))
            log_callback("[Estoque Físico] ✅ Extração de estoque concluída!")
            context.close()
    except Exception as e:
        log_callback(f"[Estoque Físico] ❌ Erro: {e}")
        errors_list.append(f"Estoque Físico: {e}")

def run_posicao_picking(log_callback, errors_list):
    try:
        log_callback("[Posições Picking] 🚀 Iniciando Robô...")
        with sync_playwright() as p:
            context = sap_infra.iniciar_navegador(p, sufixo_perfil="picking")
            page = context.pages[0] if context.pages else context.new_page()
            log_callback("[Posições Picking] 🔑 Realizando login e acessando Monitor...")
            app_frame = sap_infra.acessar_monitor_estoque(page)
            log_callback("[Posições Picking] ▶️ Executando extração de picking...")
            robo_posicao_picking.executar(page, app_frame, lambda msg: log_callback(f"[Posições Picking] {msg}"))
            log_callback("[Posições Picking] ✅ Extração de picking concluída!")
            context.close()
    except Exception as e:
        log_callback(f"[Posições Picking] ❌ Erro: {e}")
        errors_list.append(f"Posições Picking: {e}")

def run_validacao_packspec(log_callback, errors_list):
    try:
        log_callback("[Validação PackSpec] 🚀 Iniciando Robô...")
        with sync_playwright() as p:
            context = sap_infra.iniciar_navegador(p, sufixo_perfil="packspec")
            page = context.pages[0] if context.pages else context.new_page()
            log_callback("[Validação PackSpec] ▶️ Executando extração de PackSpec...")
            robo_validacao_packspec.executar(page, None, lambda msg: log_callback(f"[Validação PackSpec] {msg}"))
            log_callback("[Validação PackSpec] ✅ Extração de PackSpec concluída!")
            context.close()
    except Exception as e:
        log_callback(f"[Validação PackSpec] ❌ Erro: {e}")
        errors_list.append(f"Validação PackSpec: {e}")

def orquestrar_rpas(caminho_arquivo_excel, enviar_log):
    print = enviar_log
    print("\n" + "="*50)
    print("🚀 INICIANDO ORQUESTRAÇÃO DE VALIDAÇÃO DE ESTOQUE (MODO PARALELO)")
    print("="*50)

    # 1. Resetar arquivos e sinalizadores para sincronismo das threads
    from shared_lock import evento_atendimento_pronto, status_ordem_entrega
    evento_atendimento_pronto.clear()
    status_ordem_entrega["concluido"] = False
    status_ordem_entrega["sucesso"] = False
    status_ordem_entrega["erro"] = ""

    print("\n🧹 Limpando bases de dados antigas...")
    arquivos_limpar = [
        "atendimento_skus.csv",
        "estoque_fisico.csv",
        "pickmap_0100.csv",
        "pickmap_0200.csv",
        "packspeck.csv"
    ]
    for arquivo in arquivos_limpar:
        caminho = os.path.join(DIR_SALVAR, arquivo)
        if os.path.exists(caminho):
            try:
                os.remove(caminho)
                print(f"   -> {arquivo} removido.")
            except Exception as e:
                print(f"   -> Aviso: Não foi possível remover {arquivo}: {e}")

    errors_list = []
    
    # 2. Criar e iniciar threads
    threads = []
    
    t_entrega = threading.Thread(
        target=run_ordem_entrega,
        args=(caminho_arquivo_excel, enviar_log, errors_list),
        name="Thread-OrdemEntrega"
    )
    t_estoque = threading.Thread(
        target=run_estoque_fisico,
        args=(enviar_log, errors_list),
        name="Thread-EstoqueFisico"
    )
    t_picking = threading.Thread(
        target=run_posicao_picking,
        args=(enviar_log, errors_list),
        name="Thread-PosicoesPicking"
    )
    t_packspec = threading.Thread(
        target=run_validacao_packspec,
        args=(enviar_log, errors_list),
        name="Thread-ValidadorPackSpec"
    )
    
    threads.extend([t_entrega, t_estoque, t_picking, t_packspec])
    
    print("\n⚡ Disparando todos os robôs em paralelo...")
    for t in threads:
        t.start()
        
    # 3. Aguardar todas as threads concluírem
    for t in threads:
        t.join()
        
    print("\n" + "="*50)
    if errors_list:
        print("❌ ORQUESTRAÇÃO FINALIZADA COM FALHAS!")
        print("="*50)
        raise Exception("Falha em um ou mais robôs:\n" + "\n".join(errors_list))
    else:
        print("✅ ORQUESTRAÇÃO FINALIZADA COM SUCESSO EM PARALELO!")
        print("="*50)