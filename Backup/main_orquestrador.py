# ==========================================================
# ARQUIVO: main_orquestrador.py
# Propósito: Controlar a execução unificada de todos os robôs
# ==========================================================

import time
from playwright.sync_api import sync_playwright
import sap_infra

# Importamos os nossos robôs especialistas
import robo_ordem_entrega
import robo_estoque_fisico
import robo_posicao_picking

def orquestrar_rpas(caminho_excel, enviar_log):
    print = enviar_log
    print("=========================================================")
    print("🤖 INICIANDO ORQUESTRADOR SAP EWM")
    print("=========================================================")
    
    with sync_playwright() as p:
        # O Orquestrador é o dono do navegador!
        context = sap_infra.iniciar_navegador(p)
        page = context.pages[0] if context.pages else context.new_page()
        
        try:
            # 1. SETUP ÚNICO (Custo de carregamento pago apenas 1 vez)
            app_frame = sap_infra.acessar_monitor_estoque(page)
            print("\n✅ Setup Inicial Concluído. O SAP está pronto na tela base.")
            
            # ---------------------------------------------------------
            # EXECUÇÃO DO ROBÔ 1
            # ---------------------------------------------------------
            try:
                robo_ordem_entrega.executar(page, app_frame, caminho_excel, enviar_log)
            except Exception as e:
                print(f"❌ Falha no Robô Ordem de Entrega: {e}")
                
            # Limpa a tela para o próximo (Aperta F3 / Voltar no SAP)
            print("🧹 Limpando a tela para o próximo processo (F3)...")
            page.keyboard.press("F3")
            time.sleep(2)
            
            # ---------------------------------------------------------
            # EXECUÇÃO DO ROBÔ 2
            # ---------------------------------------------------------
            try:
                robo_estoque_fisico.executar(page, app_frame, enviar_log)
            except Exception as e:
                print(f"❌ Falha no Robô Estoque Físico: {e}")

            print("🧹 Limpando a tela para o próximo processo (F3)...")
            page.keyboard.press("F3")
            time.sleep(2)

            # ---------------------------------------------------------
            # EXECUÇÃO DO ROBÔ 3 (O que tem o Loop Batch dentro dele)
            # ---------------------------------------------------------
            try:
                robo_posicao_picking.executar(page, app_frame, enviar_log)
            except Exception as e:
                print(f"❌ Falha no Robô Posicao Picking: {e}")

            print("\n🎉 TODOS OS PROCESSOS FORAM CONCLUÍDOS!")

        except Exception as e:
            print(f"❌ ERRO CRÍTICO NO ORQUESTRADOR: {e}")
        finally:
            print("Encerrando a sessão do navegador...")
            context.close()

if __name__ == "__main__":
    orquestrar_rpas()