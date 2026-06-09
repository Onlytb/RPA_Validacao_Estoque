# ==========================================================
# ARQUIVO: robo_validacao_packspec.py
# Propósito: Validação de PackSpec (Packaging Specification) vs Atendimento
# ==========================================================

import os
import time
import shutil
import pandas as pd
import pyperclip
from datetime import datetime
from playwright.sync_api import sync_playwright
import sap_infra

# ================= CONFIGURAÇÕES ESPECÍFICAS =================
DIR_SALVAR = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque"
DIR_HISTORICO_BASES = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque\Histórico Bases"

URL_HOME = "https://ewmprd.sap.grupoboticario.digital/sap/bc/ui2/flp/FioriLaunchpad.html?sap-client=200#Shell-home"
URL_PACKSPEC = "https://ewmprd.sap.grupoboticario.digital/sap/bc/ui2/flp/FioriLaunchpad.html?sap-client=200#EWMPackagingSpecification-maintain"

# ================= FLUXO PRINCIPAL DO ROBÔ =================

def executar(page, app_frame, enviar_log):
    print = enviar_log
    print("\n[Robô PackSpec] 1. Iniciando processo de Validação de PackSpec...")
    
    try:
        # --- PARTE 1: NAVEGAÇÃO DUPLA (HOME -> PACKSPEC) ---
        print("   -> 1/2: Acessando a página inicial do SAP Fiori (Home)...")
        page.goto(URL_HOME, wait_until="commit", timeout=60000)
        time.sleep(2)
        
        print("   -> 2/2: Direcionando para a transação PackSpec...")
        page.goto(URL_PACKSPEC, wait_until="commit", timeout=60000)
        time.sleep(2)
        
        app_frame = sap_infra.obter_contexto_sap(page)
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(0.8)

        # --- PARTE 2: ABRIR PESQUISA AMPLIADA ---
        print("[Robô PackSpec] 2. Abrindo painel de pesquisa ampliada...")
        try:
            # Localizador atualizado usando XPath focado no atributo lsdata fornecido
            xpath_btn = "//div[contains(@lsdata, 'Abrir pesq.ampliada') or contains(@lsdata, 'btnGV_TOGGLE_TEXT')]"
            btn_abrir = app_frame.locator(xpath_btn).first
            
            btn_abrir.wait_for(state="visible", timeout=8000)
            btn_abrir.click()
        except:
            print("   -> Fallback: XPath principal não encontrado. Buscando pelo texto visível...")
            btn_abrir_texto = app_frame.get_by_text("brir pesq.ampliada", exact=False).first
            btn_abrir_texto.click(timeout=5000)

        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(0.8)

        # --- PARTE 3: ABRIR SELEÇÃO MÚLTIPLA DO PRODUTO ---
        print("[Robô PackSpec] 3. Clicando em 'Seleção Múltipla' do Produto...")
        try:
            btn_mult_produto = app_frame.locator('div[lsdata*="btn%_P_MAT_%_APP_%-VALU_PUSH"]').first
            btn_mult_produto.wait_for(state="visible", timeout=8000)
            btn_mult_produto.click()
        except:
            print("   -> Fallback: SID técnico não encontrado. Buscando por proximidade...")
            linha_produto = app_frame.locator("tr:has-text('Produto:')").first
            linha_produto.locator('div[title="Seleção múltipla"]').first.click()

        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(0.8)

        # --- PARTE 4: VALIDAR POPUP E INJETAR PRODUTOS ---
        print("[Robô PackSpec] 4. Injetando SKUs do Atendimento...")
        titulo_popup = app_frame.get_by_text("Seleção múltipla para Produto", exact=False).first
        titulo_popup.wait_for(state="visible", timeout=15000)
        
        caminho_atendimento = os.path.join(DIR_SALVAR, "atendimento_skus.csv")
        from shared_lock import evento_atendimento_pronto, status_ordem_entrega
        if not os.path.exists(caminho_atendimento):
            print("[Robô PackSpec] 4.5 Aguardando a conclusão do robô Ordem de Entrega...")
            # Espera pelo sinalizador de conclusão do Ordem de Entrega (timeout de 5 minutos)
            concluido_a_tempo = evento_atendimento_pronto.wait(timeout=300)
            
            if not concluido_a_tempo:
                # Fallback: Se o arquivo apareceu mesmo sem o evento ser setado (ex: standalone manual)
                if not os.path.exists(caminho_atendimento):
                    raise Exception("Tempo limite esgotado aguardando o robô Ordem de Entrega.")
            else:
                if status_ordem_entrega["concluido"] and not status_ordem_entrega["sucesso"]:
                    raise Exception(f"O robô Ordem de Entrega falhou. Abortando execução. Erro: {status_ordem_entrega['erro']}")

        df_atend = pd.read_csv(caminho_atendimento, dtype=str)
        skus_unicos = df_atend.iloc[:, 3].dropna().astype(str).str.strip().unique().tolist()
        
        from shared_lock import clipboard_lock
        with clipboard_lock:
            print(f"   -> Copiando {len(skus_unicos)} produtos únicos para a memória...")
            pyperclip.copy("\n".join(skus_unicos))
            time.sleep(0.5)

            print("   -> Colando os valores no SAP (Shift+F12)...")
            page.keyboard.press("Shift+F12")
            sap_infra.aguardar_carregamento_sap(app_frame)
            time.sleep(0.8)

            print("   -> Confirmando a seleção múltipla (F8)...")
            page.keyboard.press("F8")
            sap_infra.aguardar_carregamento_sap(app_frame)
            time.sleep(0.8)

        # --- PARTE 5: REMOVER LIMITE E EXECUTAR PESQUISA ---
        print("[Robô PackSpec] 5. Ajustando parâmetros e executando pesquisa...")
        try:
            campo_max = app_frame.locator('input[lsdata*="txtP_MAXROW"]').first
            campo_max.fill("")
        except:
            print("   -> Fallback: Localizando campo Máx Ocorrências pelo atributo de título...")
            campo_max = app_frame.locator('input[title="Nº máximo de entradas selecionadas"]').first
            campo_max.fill("")
            
        time.sleep(0.5)

        print("   -> Acionando 'Pesquisa ampliada' (F8 / Executar)...")
        try:
            btn_pesquisa = app_frame.locator('div[lsdata*="btnCMD_START_ADVANCED"]').first
            btn_pesquisa.click()
        except:
            print("   -> Fallback: Clicando em Pesquisa ampliada pelo texto...")
            app_frame.get_by_text("esquisa ampliada", exact=False).last.click()

        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(2)

        # --- PARTE 6: EXPORTAÇÃO E TRATAMENTO DE DADOS ---
        print("[Robô PackSpec] 6. Exportando resultados...")
        btn_exportar = app_frame.locator('div[id^="_MB_EXPORT"][title="Exportar"]').last
        btn_exportar.wait_for(state="visible", timeout=15000)
        btn_exportar.click()
        time.sleep(1.5)

        try:
            app_frame.get_by_text("Planilha eletrônica", exact=False).last.click(timeout=3000)
        except:
            page.get_by_text("Planilha eletrônica", exact=False).last.click(timeout=3000)

        print("   -> Resolvendo popups de download do SAP...")
        try:
            app_frame.locator('span[id$="header-title-txt"]:has-text("Exportar como")').first.wait_for(state="visible", timeout=15000)
        except: pass
        time.sleep(1)
        page.keyboard.press("Shift+F8")
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(2)

        print("   -> Interceptando download da planilha...")
        with page.expect_download(timeout=120000) as download_info:
            try:
                app_frame.locator('span[id$="header-title-txt"]:has-text("Inserir nome de arquivo para gravar")').first.wait_for(state="visible", timeout=15000)
            except: pass
            time.sleep(1)
            page.keyboard.press("Control+Enter")
            time.sleep(1)
            page.keyboard.press("Enter") 

        download = download_info.value
        temp_path = os.path.join(DIR_SALVAR, "temp_packspeck.xlsx")
        final_path = os.path.join(DIR_SALVAR, "packspeck.csv")

        if not os.path.exists(DIR_SALVAR): os.makedirs(DIR_SALVAR)
        if os.path.exists(temp_path): os.remove(temp_path)
        if os.path.exists(final_path): os.remove(final_path)

        download.save_as(temp_path)

        # Copia de Segurança para Auditoria
        if not os.path.exists(DIR_HISTORICO_BASES): os.makedirs(DIR_HISTORICO_BASES)
        nome_historico = f"packspeck_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        caminho_hist = os.path.join(DIR_HISTORICO_BASES, nome_historico)
        shutil.copy(temp_path, caminho_hist)

        # Conversão para CSV via Pandas
        print("[Robô PackSpec] 7. Convertendo e salvando o arquivo final...")
        try:
            df_pack = pd.read_excel(temp_path, engine="openpyxl", dtype=str)
            df_pack.to_csv(final_path, index=False, encoding='utf-8-sig')
            
            os.remove(temp_path)
            print(f"✅ SUCESSO! Relatório PackSpec gerado e salvo na base de dados.")
            print(f"   -> Histórico salvo como: {nome_historico}")
        except Exception as e:
            print(f"❌ Erro Crítico ao converter a base PackSpec: {e}")
            raise e

    except Exception as e:
        print(f"\n❌ Erro na execução do Robô PackSpec: {e}")
        raise e


# ==========================================================
# MODO STANDALONE (PARA TESTES ISOLADOS)
# ==========================================================
if __name__ == "__main__":
    print("=========================================================")
    print("🔧 MODO DE TESTE ISOLADO - ROBÔ PACKSPEC")
    print("=========================================================")
    
    def mock_enviar_log(mensagem):
        print(mensagem)
        
    with sync_playwright() as p:
        context = sap_infra.iniciar_navegador(p)
        page = context.pages[0] if context.pages else context.new_page()

        try:
            print("\n[Setup Teste] Iniciando a macro do robô...\n")
            print("-" * 50)
            
            executar(page, None, mock_enviar_log)
            
            print("-" * 50)
            print("🎉 Fim do Teste Isolado!")

        except Exception as e:
            print(f"\n❌ ERRO DURANTE O TESTE ISOLADO: {e}")
            
        finally:
            print("\n[Setup Teste] Fechando navegador...")
            context.close()