# ==========================================================
# ARQUIVO: robo_posicao_picking.py
# Propósito: Download múltiplo do relatório de Posições Picking
# ==========================================================

import os
import time
import pandas as pd
from playwright.sync_api import sync_playwright
import sap_infra
import shutil
from datetime import datetime

# ================= CONFIGURAÇÕES ESPECÍFICAS =================
DIR_SALVAR = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque"
DIR_HISTORICO_BASES = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque\Histórico Bases"

# Aqui definimos todas as rodadas que o robô fará no mesmo script.
RODADAS = [
    {"de": "0100", "ate": "0102", "arquivo": "pickmap_0100.csv"},
    {"de": "0200", "ate": "0202", "arquivo": "pickmap_0200.csv"}
]

# ================= FLUXO PRINCIPAL DO ROBÔ =================

def executar(page, app_frame, enviar_log):
        print = enviar_log
        
        try:
            print("\n[Robô Pickmap] 1. Preparando a árvore de navegação (Setup Único)...")
            
            # --- SETUP ÚNICO (Fora do Loop) ---
            print("   -> 1/2: Focando na subpasta 'Posição no depósito'...")
            try:
                subpasta = app_frame.get_by_text("Posição no depósito", exact=True).first
                subpasta.scroll_into_view_if_needed()
                subpasta.click(timeout=5000)
                time.sleep(1)
                
                print("   -> 2/2: Expandindo a subpasta (Ctrl + +)...")
                page.keyboard.press("Control++")
                time.sleep(0.3)
                page.keyboard.press("Control+NumpadAdd")
                sap_infra.aguardar_carregamento_sap(app_frame)
                time.sleep(0.8)
            except Exception as e:
                print("   -> Aviso: Não foi possível focar em 'Posição no depósito'. Tentando continuar...")

            # ================= INÍCIO DO LOOP BATCH =================
            for index, rodada in enumerate(RODADAS):
                print(f"\n[Robô Pickmap] === INICIANDO RODADA {index + 1}/{len(RODADAS)}: {rodada['de']} até {rodada['ate']} ===")
                
                # --- NAVEGAÇÃO DINÂMICA DA ÁRVORE (Trás para frente) ---
                print("   -> Resolvendo árvore de navegação via lsdata...")
                
                # Mapeamento dos locators com XPath baseado no lsdata
                loc_alvo = app_frame.locator("xpath=//span[contains(@lsdata, 'Atrib.pos.fix.dep.')]").first
                loc_meio = app_frame.locator("xpath=//span[contains(@lsdata, 'Posição no depósito')]").first
                loc_raiz = app_frame.locator("xpath=//span[contains(@lsdata, 'Estoque e posição no depósito')]").first

                try:
                    if loc_alvo.is_visible():
                        print("   -> 1/2: Alvo 'Atrib.pos.fix.dep.' já está visível. Focando diretamente...")
                        loc_alvo.scroll_into_view_if_needed()
                        loc_alvo.click(timeout=5000)

                    elif loc_meio.is_visible():
                        print("   -> 1/2: Pasta 'Posição no depósito' visível. Expandindo...")
                        loc_meio.scroll_into_view_if_needed()
                        loc_meio.click(timeout=5000)
                        page.keyboard.press("Control+NumpadAdd")
                        sap_infra.aguardar_carregamento_sap(app_frame)
                        time.sleep(0.8)
                        loc_alvo.click(timeout=5000)

                    elif loc_raiz.is_visible():
                        print("   -> 1/2: Apenas a raiz está visível. Expandindo níveis...")
                        loc_raiz.scroll_into_view_if_needed()
                        loc_raiz.click(timeout=5000)
                        page.keyboard.press("Control+NumpadAdd")
                        sap_infra.aguardar_carregamento_sap(app_frame)
                        time.sleep(0.8)
                        
                        loc_meio.click(timeout=5000)
                        page.keyboard.press("Control+NumpadAdd")
                        sap_infra.aguardar_carregamento_sap(app_frame)
                        time.sleep(0.8)
                        
                        loc_alvo.click(timeout=5000)
                    else:
                        raise Exception("Nenhum nó de referência encontrado na árvore do SAP.")

                    # Aciona a transação selecionada
                    print("   -> 2/2: Acessando a opção alvo (Shift + F10 duplo)...")
                    time.sleep(0.5)
                    page.keyboard.down("Shift") 
                    page.keyboard.press("F10")
                    time.sleep(0.2)             
                    page.keyboard.press("F10")
                    page.keyboard.up("Shift")   

                    sap_infra.aguardar_carregamento_sap(app_frame)
                    time.sleep(1)

                except Exception as e:
                    raise Exception(f"Erro Crítico na navegação da árvore: {e}")

                # --- PARTE C: PREENCHER FILTROS VIA ÂNCORA DE FOCO ---
                print(f"   -> Preenchendo campos de Tipo de Depósito ({rodada['de']} a {rodada['ate']})...")
                try:
                    # 1. Clica no título exato da tela para fixar o cursor inicial
                    titulo_tela = app_frame.locator('td[role="heading"]:has-text("Posição no depósito")').first
                    titulo_tela.click(force=True, timeout=5000)
                except:
                    # Fallback caso o seletor exato falhe
                    app_frame.get_by_text("Posição no depósito", exact=True).first.click(force=True)
                
                time.sleep(0.5)

                # 2. Dá exatamente 2 Tabs para chegar no campo "De"
                for _ in range(2):
                    page.keyboard.press("Tab")
                    time.sleep(0.3)

                # 3. Digita o valor "De"
                page.keyboard.type(rodada["de"])
                time.sleep(0.3)
                
                # 4. Pula para o campo "Até" com 1 Tab
                page.keyboard.press("Tab")
                time.sleep(0.2)
                
                # 5. Digita o valor "Até"
                page.keyboard.type(rodada["ate"])
                time.sleep(0.5)

                # --- NOVO: ABRIR SELEÇÃO MÚLTIPLA E INSERIR SKUS (APENAS NA 1ª RODADA) ---
                if index == 0:
                    print("   -> [Primeira Rodada] Abrindo tela de Seleção Múltipla para Produto (SKU)...")
                    try:
                        # Clica no botão de seleção múltipla do Produto
                        xpath_produto = "xpath=//div[@title='Seleção múltipla' and contains(@lsdata, 'S_MATNR') and contains(@lsdata, 'VALU_PUSH')]"
                        btn_multipla_produto = app_frame.locator(xpath_produto).first
                        btn_multipla_produto.scroll_into_view_if_needed()
                        btn_multipla_produto.click(timeout=10000)
                        
                        sap_infra.aguardar_carregamento_sap(app_frame)
                        time.sleep(1.5)
                        print("   -> ✅ Tela de Seleção Múltipla aberta com sucesso!")
                        
                        # 1. LER O CSV E PREPARAR A ÁREA DE TRANSFERÊNCIA (CLIPBOARD)
                        caminho_csv = os.path.join(DIR_SALVAR, "atendimento_skus.csv")
                        from shared_lock import evento_atendimento_pronto, status_ordem_entrega
                        if not os.path.exists(caminho_csv):
                            print("   -> Aguardando a conclusão do robô Ordem de Entrega...")
                            # Espera pelo sinalizador de conclusão do Ordem de Entrega (timeout de 5 minutos)
                            concluido_a_tempo = evento_atendimento_pronto.wait(timeout=300)
                            
                            if not concluido_a_tempo:
                                # Fallback: Se o arquivo apareceu mesmo sem o evento ser setado (ex: standalone manual)
                                if not os.path.exists(caminho_csv):
                                    raise Exception("Tempo limite esgotado aguardando o robô Ordem de Entrega.")
                            else:
                                if status_ordem_entrega["concluido"] and not status_ordem_entrega["sucesso"]:
                                    raise Exception(f"O robô Ordem de Entrega falhou. Abortando execução. Erro: {status_ordem_entrega['erro']}")

                        print("   -> Lendo SKUs do arquivo...")
                        # Lê o arquivo identificando o separador automaticamente
                        df_skus = pd.read_csv(caminho_csv, sep=None, engine='python', dtype=str) 
                        
                        # Filtra a coluna, remove nulos e duplicados
                        skus_unicos = df_skus['Produto'].dropna().drop_duplicates()
                        
                        from shared_lock import clipboard_lock
                        with clipboard_lock:
                            # Envia para a área de transferência
                            skus_unicos.to_clipboard(index=False, header=False)
                            print(f"   -> {len(skus_unicos)} SKUs únicos copiados!")

                            # 2. COLAR NO SAP VIA ATALHO
                            print("   -> Colando os SKUs via atalho (Shift + F12)...")
                            page.keyboard.press("Shift+F12")
                            sap_infra.aguardar_carregamento_sap(app_frame)
                            time.sleep(1.5)
                            
                            # 3. CONFIRMAR A JANELA DE SELEÇÃO MÚLTIPLA
                            print("   -> Confirmando a seleção múltipla (F8)...")
                            page.keyboard.press("F8")
                            sap_infra.aguardar_carregamento_sap(app_frame)
                            time.sleep(1.5)
                        
                    except Exception as e:
                        raise Exception(f"Falha ao processar os SKUs na Seleção Múltipla: {e}")
                else:
                    print("   -> [Rodadas Seguintes] Os SKUs já estão no filtro do SAP. Pulando etapa de inserção...")

                # --- PARTE D: EXECUTAR E EXPORTAR ---
                print("   -> Executando consulta (F8)...")
                page.keyboard.press("F8")
                sap_infra.aguardar_carregamento_sap(app_frame)
                time.sleep(1.5)

                print("   -> Iniciando exportação...")
                # CORREÇÃO: Usando .first para pegar o botão da tela ativa (topo do código)
                btn_exportar = app_frame.locator('div[id^="_MB_EXPORT"][title="Exportar"]').first
                btn_exportar.wait_for(state="visible", timeout=15000)
                btn_exportar.click()
                time.sleep(1.5)
                
                # CORREÇÃO: Usando .first para pegar a opção "Planilha eletrônica" correta
                try: 
                    app_frame.get_by_text("Planilha eletrônica", exact=False).first.click(timeout=3000)
                except: 
                    page.get_by_text("Planilha eletrônica", exact=False).first.click(timeout=3000)

                print("   -> Resolvendo popups de download...")
                popup_sap = app_frame.locator('[role="dialog"], .urPW').first # Corrigido aqui também por segurança!
                popup_sap.wait_for(state="visible", timeout=15000)
                time.sleep(1)
                page.keyboard.press("Shift+F8")
                sap_infra.aguardar_carregamento_sap(app_frame)
                time.sleep(2)

                print("   -> Interceptando arquivo do SAP...")
                with page.expect_download(timeout=1200000) as download_info:
                    app_frame.locator('[id="UpDownDialogChoose"]').wait_for(state="attached", timeout=15000)
                    page.keyboard.press("Control+Enter")
                    time.sleep(1)
                    page.keyboard.press("Enter") 

                # --- PARTE E: SALVANDO E CONVERTENDO ---
                print("   -> Convertendo para CSV e salvando...")
                download = download_info.value
                temp_path = os.path.join(DIR_SALVAR, "temp_pickmap.xlsx")
                final_path = os.path.join(DIR_SALVAR, rodada['arquivo'])

                if not os.path.exists(DIR_SALVAR): os.makedirs(DIR_SALVAR)
                if os.path.exists(temp_path): os.remove(temp_path)
                if os.path.exists(final_path): os.remove(final_path)
                
                download.save_as(temp_path)

                # === INÍCIO AUDITORIA (CÓPIA PARA HISTÓRICO) ===
                if not os.path.exists(DIR_HISTORICO_BASES): os.makedirs(DIR_HISTORICO_BASES)
                nome_historico = f"Base_Pickmap_{rodada['de']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
                caminho_hist = os.path.join(DIR_HISTORICO_BASES, nome_historico)
                shutil.copy(temp_path, caminho_hist)
                print(f"   -> Cópia de auditoria salva em: {nome_historico}")
                # === FIM AUDITORIA ===

                try:
                    df = pd.read_excel(temp_path, engine="openpyxl", dtype=str)
                    df.to_csv(final_path, index=False, encoding='utf-8-sig')
                    
                    print(f"   ✅ Arquivo da rodada salvo com sucesso em: {final_path}")
                    print(f"   -> Total de registros exportados: {len(df)}")
                    
                    os.remove(temp_path)
                except Exception as e:
                    print(f"   ❌ Erro ao converter arquivo desta rodada: {e}")

                time.sleep(1)

                # Como a árvore fica na lateral, não precisamos apertar nada. O loop recomeça.
                if index < len(RODADAS) - 1:
                    print("   -> Preparando para a próxima rodada na árvore lateral...")

            # ================= FIM DO LOOP BATCH =================

            print("\n🚀 Todos os relatórios Pickmap foram extraídos e tratados com sucesso!")

        except Exception as e:
            print(f"\n❌ Erro na execução: {e}")
            raise e

# ==========================================================
# MODO STANDALONE (PARA TESTES ISOLADOS FORA DO ORQUESTRADOR)
# ==========================================================
if __name__ == "__main__":
    print("=========================================================")
    print("🔧 MODO DE TESTE ISOLADO - ROBÔ POSIÇÃO PICKING")
    print("=========================================================")
    
    def mock_enviar_log(mensagem):
        print(mensagem)
        
    with sync_playwright() as p:
        context = sap_infra.iniciar_navegador(p)
        page = context.pages[0] if context.pages else context.new_page()

        try:
            print("\n[Setup Teste] Logando no SAP e acessando tela inicial...")
            app_frame = sap_infra.acessar_monitor_estoque(page)
            print("[Setup Teste] Sucesso! Iniciando a macro do robô...\n")
            print("-" * 50)
            
            executar(page, app_frame, mock_enviar_log)
            
            print("-" * 50)
            print("🎉 Fim do Teste Isolado!")

        except Exception as e:
            print(f"\n❌ ERRO DURANTE O TESTE ISOLADO: {e}")
            
        finally:
            print("\n[Setup Teste] O navegador será fechado em 5 segundos...")
            time.sleep(5)
            context.close()