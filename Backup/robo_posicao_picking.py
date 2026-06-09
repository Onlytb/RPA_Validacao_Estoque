# ==========================================================
# ARQUIVO: robo_posicao_picking.py
# Propósito: Download múltiplo do relatório de Posições Picking
# ==========================================================

import os
import time
import pandas as pd
from playwright.sync_api import sync_playwright
import sap_infra

# ================= CONFIGURAÇÕES ESPECÍFICAS =================
DIR_SALVAR = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque"

# Aqui definimos todas as rodadas que o robô fará no mesmo script.
# Se no futuro precisar de '0300', basta adicionar mais uma linha nesta lista!
RODADAS = [
    {"de": "0100", "ate": "0102", "arquivo": "pickmap_0100.csv"},
    {"de": "0200", "ate": "0202", "arquivo": "pickmap_0200.csv"}
]

# ================= FLUXO PRINCIPAL DO ROBÔ =================

def executar(page, app_frame, enviar_log):
        print = enviar_log
        
        try:
            # 1. Macro Inicial: Fiori -> Login -> E001/SAP
            #app_frame = sap_infra.acessar_monitor_estoque(page)

            print("\n[Robô Pickmap] 1. Preparando a árvore de navegação...")
            
            # --- PARTE A: EXPANDIR TUDO (Feito apenas 1 vez) ---
            try:
                app_frame.locator('div[title*="Expandir tudo"]').first.click(timeout=5000)
            except:
                page.keyboard.press("Shift+F1")
            
            sap_infra.aguardar_carregamento_sap(app_frame)
            time.sleep(2)

            # ================= INÍCIO DO LOOP BATCH =================
            for rodada in RODADAS:
                print(f"\n=========================================================")
                print(f"🔄 INICIANDO EXTRAÇÃO: Filtro {rodada['de']} até {rodada['ate']}")
                print(f"=========================================================")
                
                # --- PARTE B: CLICAR NO MENU (RESETA A TELA DE FILTROS) ---
                print("   -> Procurando 'Atrib.pos.fix.dep.' na árvore...")
                try:
                    app_frame.locator('div[id^="tree#"]').first.click(timeout=3000)
                    page.keyboard.press("Home") # Joga o scroll pro topo para garantir a busca
                    time.sleep(0.5)
                except:
                    page.keyboard.press("Tab") 
                    
                seletor_texto = app_frame.get_by_text("Atrib.pos.fix.dep.", exact=True)
                seletor_linha_298 = app_frame.locator('span[id^="tree#"][id$="#298#1#1#i"]')

                encontrou = False
                for tentativa in range(40): 
                    if seletor_texto.count() > 0 and seletor_texto.first.is_visible():
                        alvo = seletor_texto.first
                        alvo.scroll_into_view_if_needed()
                        alvo.click()
                        time.sleep(0.5)
                        alvo.dblclick()
                        encontrou = True
                        break
                    elif seletor_linha_298.count() > 0 and seletor_linha_298.first.is_visible():
                        alvo = seletor_linha_298.first
                        alvo.scroll_into_view_if_needed()
                        alvo.click()
                        time.sleep(0.5)
                        alvo.dblclick()
                        encontrou = True
                        break
                    
                    page.keyboard.press("PageDown")
                    time.sleep(0.8) 
                    
                if not encontrou:
                    raise Exception("A opção 'Atrib.pos.fix.dep.' não apareceu na tela.")
                
                sap_infra.aguardar_carregamento_sap(app_frame)
                time.sleep(2)

                # --- PARTE C: PREENCHER FILTROS E EXECUTAR ---
                print(f"   -> Preenchendo campos de Tipo de Depósito...")
                campo_de = app_frame.locator('input[lsdata*="S_LGTYP-LOW"]')
                campo_ate = app_frame.locator('input[lsdata*="S_LGTYP-HIGH"]')

                campo_de.wait_for(state="visible", timeout=30000)
                time.sleep(1) 
                
                sap_infra.limpar_e_preencher_seletor(app_frame, 'input[lsdata*="S_LGTYP-LOW"]', rodada['de'])
                time.sleep(0.5)
                sap_infra.limpar_e_preencher_seletor(app_frame, 'input[lsdata*="S_LGTYP-HIGH"]', rodada['ate'])
                time.sleep(0.5)

                page.keyboard.press("Tab")
                time.sleep(0.5)
                
                print("   -> Executando consulta (F8)...")
                page.keyboard.press("F8")
                sap_infra.aguardar_carregamento_sap(app_frame)
                time.sleep(3)

                # --- PARTE D: EXPORTAÇÃO ---
                print("   -> Iniciando Exportação...")
                btn_exportar = app_frame.locator('div[id^="_MB_EXPORT"][title="Exportar"]').last
                btn_exportar.wait_for(state="visible", timeout=15000)
                btn_exportar.click()
                time.sleep(1.5)
                
                try:
                    app_frame.get_by_text("Planilha eletrônica", exact=False).last.click(timeout=3000)
                except:
                    page.get_by_text("Planilha eletrônica", exact=False).last.click(timeout=3000)

                popup_sap = app_frame.locator('[role="dialog"], .urPW').last
                popup_sap.wait_for(state="visible", timeout=15000)
                time.sleep(1)
                page.keyboard.press("Shift+F8")
                sap_infra.aguardar_carregamento_sap(app_frame)

                app_frame.locator('[id="UpDownDialogChoose"]').wait_for(state="attached", timeout=15000)
                
                print("   -> Interceptando download...")
                with page.expect_download(timeout=120000) as download_info:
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

                try:
                    # Lê o arquivo que o SAP baixou (forçando formato de texto para não perder zeros)
                    df = pd.read_excel(temp_path, engine="openpyxl", dtype=str)
                    
                    # Como o SAP JÁ filtrou os dados pela tela, apenas salvamos direto como CSV!
                    df.to_csv(final_path, index=False, encoding='utf-8-sig')
                    
                    print(f"   ✅ Arquivo da rodada salvo com sucesso em: {final_path}")
                    print(f"   -> Total de registros exportados: {len(df)}")
                    
                    os.remove(temp_path)
                except Exception as e:
                    print(f"   ❌ Erro ao converter arquivo desta rodada: {e}")

                time.sleep(3)
            # ================= FIM DO LOOP BATCH =================

            print("\n🚀 Todos os relatórios Pickmap foram extraídos e tratados com sucesso!")

        except Exception as e:
            print(f"\n❌ Erro na execução: {e}")
            if sap_infra.MODO_OCULTO:
                page.screenshot(path="erro_posicao_picking.png", full_page=True)


if __name__ == "__main__":
    executar()