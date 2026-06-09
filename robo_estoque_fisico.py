# ==========================================================
# ARQUIVO: robo_estoque_fisico.py
# Propósito: Download e tratamento do relatório de Estoque Físico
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
ARQUIVO_CSV_FINAL = "estoque_fisico.csv"
ARQUIVO_ATENDIMENTO = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque\atendimento_skus.csv"

# ================= FLUXO PRINCIPAL DO ROBÔ =================

def executar(page, app_frame, enviar_log):
    print = enviar_log
    print("\n[Robô Estoque] 1. Iniciando processo com sessão ativa...")
    
    try:
        # --- NAVEGAÇÃO DINÂMICA DA ÁRVORE (Via lsdata) ---
        print("\n[Robô Estoque] 1. Resolvendo árvore de navegação via lsdata...")

        # Locators com XPath baseados no lsdata fornecido
        loc_alvo = app_frame.locator("xpath=//span[contains(@lsdata, 'Estoque disponível')]").first
        loc_raiz = app_frame.locator("xpath=//span[contains(@lsdata, 'Estoque e posição no depósito')]").first

        try:
            if loc_alvo.is_visible():
                print("   -> 1/2: Alvo 'Estoque disponível' já está visível. Focando diretamente...")
                loc_alvo.scroll_into_view_if_needed()
                loc_alvo.click(timeout=5000)

            elif loc_raiz.is_visible():
                print("   -> 1/2: Pasta raiz 'Estoque e posição no depósito' visível. Expandindo...")
                loc_raiz.scroll_into_view_if_needed()
                loc_raiz.click(timeout=5000)
                page.keyboard.press("Control+NumpadAdd")
                sap_infra.aguardar_carregamento_sap(app_frame)
                time.sleep(0.8)
                loc_alvo.click(timeout=5000)
                
            else:
                # Fallback de segurança: Se a árvore estiver bagunçada, reseta e tenta de novo
                print("   -> Aviso: Nós principais não visíveis. Resetando a árvore (Comprimir tudo)...")
                btn_comprimir = app_frame.locator("xpath=//div[contains(@lsdata, 'Comprimir tudo')]").first
                if btn_comprimir.is_visible():
                    btn_comprimir.click(timeout=5000)
                    sap_infra.aguardar_carregamento_sap(app_frame)
                    time.sleep(1)
                
                loc_raiz.scroll_into_view_if_needed()
                loc_raiz.click(timeout=5000)
                page.keyboard.press("Control+NumpadAdd")
                sap_infra.aguardar_carregamento_sap(app_frame)
                time.sleep(0.8)
                loc_alvo.click(timeout=5000)

            # Aciona a transação selecionada via atalho padrão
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
            raise Exception(f"Erro Crítico na navegação da árvore de Estoque Físico: {e}")

        # ================= INÍCIO DAS NOVAS ETAPAS DE FILTRO =================
        from shared_lock import evento_atendimento_pronto, status_ordem_entrega
        if not os.path.exists(ARQUIVO_ATENDIMENTO):
            print("[Robô Estoque] 1.5 Aguardando a conclusão do robô Ordem de Entrega...")
            # Espera pelo sinalizador de conclusão do Ordem de Entrega (timeout de 5 minutos)
            concluido_a_tempo = evento_atendimento_pronto.wait(timeout=300)
            
            if not concluido_a_tempo:
                # Fallback: Se o arquivo apareceu mesmo sem o evento ser setado (ex: standalone manual)
                if not os.path.exists(ARQUIVO_ATENDIMENTO):
                    raise Exception("Tempo limite esgotado aguardando o robô Ordem de Entrega.")
            else:
                if status_ordem_entrega["concluido"] and not status_ordem_entrega["sucesso"]:
                    raise Exception(f"O robô Ordem de Entrega falhou. Abortando execução. Erro: {status_ordem_entrega['erro']}")

        print("[Robô Estoque] 1.6 Lendo arquivo de atendimento e inserindo filtros...")
        try:
            # Lê o CSV garantindo que os produtos não percam zeros à esquerda
            df_skus = pd.read_csv(ARQUIVO_ATENDIMENTO, dtype={'Produto': str})
            skus_unicos = df_skus['Produto'].dropna().unique()
        except Exception as e:
            print(f"❌ Erro ao ler o arquivo de atendimento: {e}")
            raise e

        # 1. Filtro de Produtos (Navegação via XPath com lsdata)
        print("   -> Clicando no botão de Seleção Múltipla do Produto...")
        
        # Localiza o botão de seleção múltipla especificamente atrelado ao campo de Produto (MATNR)
        loc_selecao_produto = app_frame.locator("xpath=//div[contains(@lsdata, '%_S_MATNR_%_APP_%-VALU_PUSH')]").first
        
        try:
            loc_selecao_produto.wait_for(state="visible", timeout=10000)
            loc_selecao_produto.click()
        except Exception as e:
            print(f"❌ Erro ao tentar clicar na Seleção Múltipla de Produto: {e}")
            raise e
        
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(1)

        from shared_lock import clipboard_lock
        with clipboard_lock:
            # Copia a lista de SKUs direto para a Área de Transferência do Windows
            pd.Series(skus_unicos).to_clipboard(index=False, header=False)
            print(f"   -> {len(skus_unicos)} SKUs únicos copiados para a área de transferência.")
            
            print("   -> Colando produtos (Shift+F12) e confirmando (F8)...")
            page.keyboard.press("Shift+F12") # Cola da área de transferência
            time.sleep(1)
            page.keyboard.press("F8")        # Confirma o popup de seleção
            sap_infra.aguardar_carregamento_sap(app_frame)
            time.sleep(1)

        # 2. Filtro de Tipo de Estoque (Navegação via XPath com lsdata)
        print("   -> Preenchendo Tipo de Estoque 'F2'...")
        
        # Localiza o campo de Tipo de Estoque especificamente atrelado ao campo STCAT
        loc_tipo_estoque = app_frame.locator("xpath=//input[contains(@lsdata, 'ctxtS_STCAT-LOW')]").first
        
        try:
            loc_tipo_estoque.wait_for(state="visible", timeout=10000)
            loc_tipo_estoque.click() # Clica para garantir o foco no elemento
            loc_tipo_estoque.fill("F2") # Preenche diretamente com F2
        except Exception as e:
            print(f"❌ Erro ao tentar preencher o campo Tipo de Estoque: {e}")
            raise e
            
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(0.5)

        # ================= FIM DAS NOVAS ETAPAS DE FILTRO =================

        # 2. Executar Filtro (Consultar)
        print("[Robô Estoque] 2. Disparando Consulta (F8)...")
        page.keyboard.press("F8")
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(1)

        print("   -> Confirmando caixa de diálogo (Sim)...")
        # Localiza o botão 'Sim' combinando o btnBUTTON_1 do lsdata e o title de segurança
        btn_sim = app_frame.locator("xpath=//div[contains(@lsdata, 'btnBUTTON_1') and @title='Sim']").first
        
        try:
            # Aguarda até 10 segundos para o popup aparecer e clica
            btn_sim.wait_for(state="visible", timeout=10000)
            btn_sim.click()
            print("   -> Botão 'Sim' clicado com sucesso.")
        except Exception as e:
            # Mantemos um aviso caso a caixa de diálogo não apareça (o que pode ocorrer se a consulta for pequena)
            print(f"   -> Aviso: Caixa de diálogo 'Sim' não encontrada ou não foi necessária. Seguindo fluxo... (Erro: {e})")
            
        # Aguarda o carregamento da tabela principal após confirmar
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(2)

        # 3. Exportação (Sem layout prévio)
        print("[Robô Estoque] 3. Iniciando Exportação...")
        
        # Localiza o botão de exportar específico da barra de ferramentas (ALV) usando lsdata
        btn_exportar = app_frame.locator("xpath=//div[contains(@lsdata, 'dbtn&MB_EXPORT') and @title='Exportar']").first
        
        try:
            # Espera o botão ficar visível e interativo
            btn_exportar.wait_for(state="visible", timeout=15000)
            btn_exportar.click()
            print("   -> Botão 'Exportar' clicado.")
        except Exception as e:
            print(f"❌ Erro ao tentar clicar no botão Exportar: {e}")
            raise e
            
        time.sleep(1.5)

        print("   -> Selecionando 'Planilha eletrônica'...")
        try:
            # Trocado de .last para .first para evitar menus fantasmas
            app_frame.get_by_text("Planilha eletrônica", exact=False).first.click(timeout=3000)
        except:
            page.get_by_text("Planilha eletrônica", exact=False).first.click(timeout=3000)

        # 4. Lida com os Popups de Download
        print("[Robô Estoque] 4. Resolvendo Popups de Exportação...")
        popup_sap = app_frame.locator('[role="dialog"], .urPW').last
        popup_sap.wait_for(state="visible", timeout=15000)
        time.sleep(1)
        page.keyboard.press("Shift+F8") # Atalho SAP para Continuar/Confirmar
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(2)

        print("   -> Interceptando arquivo...")
        with page.expect_download(timeout=120000) as download_info:
            popup_sap.wait_for(state="visible", timeout=15000)
            time.sleep(1)
            page.keyboard.press("Control+Enter")
            time.sleep(1)
            page.keyboard.press("Enter") 

        # 5. Tratamento de Dados (Pandas)
        print("[Robô Estoque] 5. Tratando arquivo com Pandas...")
        download = download_info.value
        temp_path = os.path.join(DIR_SALVAR, "temp_estoque.xlsx")
        final_path = os.path.join(DIR_SALVAR, ARQUIVO_CSV_FINAL)

        if not os.path.exists(DIR_SALVAR): os.makedirs(DIR_SALVAR)
        download.save_as(temp_path)

        # === INÍCIO AUDITORIA (CÓPIA PARA HISTÓRICO) ===
        if not os.path.exists(DIR_HISTORICO_BASES): os.makedirs(DIR_HISTORICO_BASES)
        nome_historico = f"Base_EstoqueFisico_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        caminho_hist = os.path.join(DIR_HISTORICO_BASES, nome_historico)
        shutil.copy(temp_path, caminho_hist)
        print(f"   -> Cópia de auditoria salva em: {nome_historico}")
        # === FIM AUDITORIA ===

        try:
            df = pd.read_excel(temp_path, engine="openpyxl", dtype=str)
            
            permitidos = ['0100', '0101', '0102', '0200', '0201', '0300', '0301']
            nome_coluna_a = df.columns[0]
            
            coluna_limpa = df[nome_coluna_a].astype(str).str.strip().str.zfill(4)
            df_filtrado = df[coluna_limpa.isin(permitidos)]
            
            df_filtrado.to_csv(final_path, index=False, encoding='utf-8-sig')
            
            print(f"✅ SUCESSO! Relatório tratado e salvo em: {final_path}")
            print(f"   -> Registros mantidos: {len(df_filtrado)} de {len(df)}")
            
            os.remove(temp_path) # Limpa o temporário

        except Exception as e:
            print(f"❌ Erro Crítico no processamento do Pandas: {e}")
            raise e

    except Exception as e:
        print(f"\n❌ Erro na execução do Robô Estoque: {e}")
        raise e


# ==========================================================
# MODO STANDALONE (PARA TESTES ISOLADOS FORA DO ORQUESTRADOR)
# ==========================================================
if __name__ == "__main__":
    print("=========================================================")
    print("🔧 MODO DE TESTE ISOLADO - ROBÔ ESTOQUE FÍSICO")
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