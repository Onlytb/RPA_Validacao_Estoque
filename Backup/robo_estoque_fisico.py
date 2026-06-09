# ==========================================================
# ARQUIVO: robo_estoque_fisico.py
# Propósito: Download e tratamento do relatório de Estoque Físico
# ==========================================================

import os
import time
import pandas as pd
from playwright.sync_api import sync_playwright
import sap_infra

# ================= CONFIGURAÇÕES ESPECÍFICAS =================
DIR_SALVAR = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque"
ARQUIVO_CSV_FINAL = "estoque_fisico.csv"

# ================= FLUXO PRINCIPAL DO ROBÔ =================

def executar(page, app_frame, enviar_log):
        print = enviar_log
        print("\n[Robô Estoque] 1. Iniciando processo com sessão ativa...")
        
        try:
            # 1. Macro Inicial: Fiori -> Login -> E001/SAP
            #app_frame = sap_infra.acessar_monitor_estoque(page)

            print("\n[Robô Estoque] 1. Navegando na árvore...")
            
            # Parte A: Expandir Tudo (Shift+F1)
            print("   -> Expandindo menus...")
            try:
                app_frame.locator('div[title*="Expandir tudo"]').first.click(timeout=5000)
            except:
                page.keyboard.press("Shift+F1")
            
            sap_infra.aguardar_carregamento_sap(app_frame)
            time.sleep(2)

            # Parte B: Localizar Linha 325 (Busca absoluta validada)
            print("   -> Localizando linha 327 (Estoque Disponível)...")
            try:
                app_frame.locator('div[id^="tree#"]').first.click(timeout=3000)
            except:
                page.keyboard.press("Tab") 

            seletor_linha = app_frame.locator('span[id^="tree#"][id$="#327#1#1#i"]')
            encontrou = False
            for _ in range(40):
                if seletor_linha.count() > 0 and seletor_linha.first.is_visible():
                    print("   -> BINGO! Linha 327 encontrada. Acessando...")
                    seletor_linha.first.dblclick()
                    encontrou = True
                    break
                page.keyboard.press("PageDown")
                time.sleep(0.8)
                
            if not encontrou:
                raise Exception("Linha 327 não encontrada.")
            
            sap_infra.aguardar_carregamento_sap(app_frame)

            # 2. Tela de Filtros
            print("[Robô Estoque] 2. Confirmando tela de filtros (F8)...")
            app_frame.locator('input[id$=":::1:34"]').wait_for(state="visible", timeout=30000)
            page.keyboard.press("F8")
            
            print("   -> Processando relatório (Aguardando SAP)...")
            sap_infra.aguardar_carregamento_sap(app_frame)
            time.sleep(3)

            # 3. Exportação (Download)
            print("[Robô Estoque] 3. Iniciando Exportação...")
            # Clica no Dropdown de Exportar
            btn_exportar = app_frame.locator('div[id^="_MB_EXPORT"][title="Exportar"]').last
            btn_exportar.wait_for(state="visible", timeout=15000)
            btn_exportar.click()

            time.sleep(1.5)
            
            # Seleciona "Planilha eletrônica"
            try:
                app_frame.get_by_text("Planilha eletrônica", exact=False).last.click(timeout=3000)
            except:
                page.get_by_text("Planilha eletrônica", exact=False).last.click(timeout=3000)

            # --- POP-UP 1: Exportar para... ---
            print("   -> Confirmando 1ª caixa (Shift+F8)...")
            app_frame.locator('div[id$="btn[20]"]').wait_for(state="visible", timeout=15000)
            page.keyboard.press("Shift+F8")
            sap_infra.aguardar_carregamento_sap(app_frame)

            # --- POP-UP 2: OK e Download ---
            print("   -> Confirmando 2ª caixa (Ctrl+Enter)...")
            app_frame.locator('[id="UpDownDialogChoose"]').wait_for(state="attached", timeout=15000)
            
            with page.expect_download(timeout=120000) as download_info:
                page.keyboard.press("Control+Enter")
                time.sleep(1)
                page.keyboard.press("Enter") # Reforço caso o SAP perca foco

            # 4. Tratamento de Dados
            print("[Robô Estoque] 4. Tratando dados do arquivo...")
            download = download_info.value
            temp_path = os.path.join(DIR_SALVAR, "temp_estoque.xlsx")
            final_path = os.path.join(DIR_SALVAR, ARQUIVO_CSV_FINAL)

            if not os.path.exists(DIR_SALVAR): os.makedirs(DIR_SALVAR)
            download.save_as(temp_path)

            try:
                # O SEGREDO 1: dtype=str força o Pandas a não converter nada para número
                df = pd.read_excel(temp_path, engine="openpyxl", dtype=str)
                
                permitidos = ['0100', '0101', '0102', '0200', '0201', '0300', '0301']
                nome_coluna_a = df.columns[0]
                
                # O SEGREDO 2: str.zfill(4) garante que se o valor for "100", ele vira "0100"
                coluna_limpa = df[nome_coluna_a].astype(str).str.strip().str.zfill(4)
                
                # Aplica o filtro
                df_filtrado = df[coluna_limpa.isin(permitidos)]
                
                # Salva o CSV final
                df_filtrado.to_csv(final_path, index=False, encoding='utf-8-sig')
                
                print(f"✅ SUCESSO! Relatório tratado e salvo em: {final_path}")
                print(f"   -> Registros mantidos: {len(df_filtrado)} de {len(df)}")
                
                os.remove(temp_path) # Limpa o temporário

            except Exception as e:
                print(f"❌ Erro no tratamento dos dados: {e}")

        except Exception as e:
            print(f"\n❌ Erro na execução: {e}")
            if sap_infra.MODO_OCULTO:
                page.screenshot(path="erro_estoque.png", full_page=True)

if __name__ == "__main__":
    executar()