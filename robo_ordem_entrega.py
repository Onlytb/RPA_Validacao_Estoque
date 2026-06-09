# ==========================================================
# ARQUIVO: robo_ordem_entrega.py
# Propósito: Download do relatório de Ordem de Entrega (Integrado ao Orquestrador)
# ==========================================================

import os
import time
import glob
import re
import pandas as pd
import pyperclip
import sap_infra
import shutil
from datetime import datetime

# ================= CONFIGURAÇÕES ESPECÍFICAS =================
DIR_ATENDIMENTOS = r"U:\Drives compartilhados\CD PR - CGS\Atendimentos"
DIR_SALVAR = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque"
DIR_HISTORICO_BASES = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque\Histórico Bases"

ID_BTN_MULT_SELECTION = "M1:46:::1:78"
ID_BTN_UPLOAD_CLIPBOARD = "M2:48::btn[24]"

# ================= FUNÇÕES DE DADOS (MOTOR DE BUSCA INTELIGENTE) =================

def obter_ultimo_arquivo_excel(diretorio):
    arquivos = glob.glob(os.path.join(diretorio, "*.xlsx"))
    if not arquivos: 
        raise Exception(f"Nenhum Excel encontrado na pasta: {diretorio}")
    return max(arquivos, key=os.path.getmtime)

def preparar_dados_area_transferencia(caminho_arquivo):
    print(f"   -> Lendo arquivo base: {os.path.basename(caminho_arquivo)}")
    
    todas_abas = pd.read_excel(caminho_arquivo, sheet_name=None, header=None, dtype=str)
    remessas_encontradas = set() 
    
    padrao_remessa = re.compile(r'^9\d{8}$') 
    
    for nome_aba, df in todas_abas.items():
        print(f"      - Escaneando a aba: '{nome_aba}'...")
        coluna_remessa = None
        
        for col in df.columns:
            amostra = df[col].head(10).dropna().astype(str).str.strip()
            if any(padrao_remessa.match(val) for val in amostra):
                coluna_remessa = col
                break 
        
        if coluna_remessa is not None:
            valores_coluna = df[coluna_remessa].dropna().astype(str).str.strip()
            valores_validos = [v for v in valores_coluna if padrao_remessa.match(v)]
            remessas_encontradas.update(valores_validos)
            print(f"         > Coluna inteligente identificada! {len(valores_validos)} remessas extraídas desta aba.")
        else:
            print(f"         > Nenhuma remessa encontrada nesta aba. Ignorando.")
    
    lista_remessas = list(remessas_encontradas)
    
    if not lista_remessas: 
        raise Exception("Nenhuma remessa válida encontrada em nenhuma aba do arquivo.")
    
    pyperclip.copy("\n".join(lista_remessas))
    return len(lista_remessas)

# ================= FLUXO PRINCIPAL DO ROBÔ =================

def executar(page, app_frame, caminho_excel, enviar_log):
    print = enviar_log
    print("\n[Robô Ordem Entrega] 1. Iniciando processo com a sessão do Orquestrador...")
    
    try:
        # --- NOVA LÓGICA DE NAVEGAÇÃO: MACRO DE RESET E EXPANÇÃO ---
        print("   -> Resetando a árvore (Comprimir Tudo)...")
        try:
            btn_comprimir = app_frame.locator('div[title*="Comprimir tudo"]').first
            btn_comprimir.wait_for(state="attached", timeout=8000)
            btn_comprimir.click()
        except:
            print("   -> Botão não achado pelo título. Forçando foco pelo ID do SAP...")
            try:
                btn_alt = app_frame.locator('[id$="btn[18]"]').first
                btn_alt.click()
            except:
                print("   -> Usando Shift+F6 (Atenção: A contagem de Tabs pode falhar).")
                page.keyboard.press("Shift+F6")

        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(0.8)

        # ================== A GRANDE CORREÇÃO (ÂNCORA DE FOCO) ==================
        print("   -> Ancorando o foco no botão após o carregamento da tela...")
        try:
            app_frame.locator('div[title*="Comprimir tudo"]').first.focus()
        except:
            app_frame.locator('[id$="btn[18]"]').first.focus()
        time.sleep(0.2)
        # ========================================================================

        print("   -> Aplicando macro de navegação (2 Tabs, Ctrl++, Tab, Seta Baixo, Ctrl++)...")
        
        # 1. Dá 2 Tabs a partir do botão para pular para dentro da árvore
        page.keyboard.press("Tab")
        time.sleep(0.2)
        page.keyboard.press("Tab")
        time.sleep(0.2)

        # 2. Expande o nó raiz ("Saída")
        page.keyboard.press("Control++")
        time.sleep(0.3)
        page.keyboard.press("Control+NumpadAdd") 
        time.sleep(0.7)

        # 3. Tab novamente
        page.keyboard.press("Tab")
        time.sleep(0.2)

        # 4. Seta para baixo
        page.keyboard.press("ArrowDown")
        time.sleep(0.2)

        # 5. Expande a subpasta
        page.keyboard.press("Control++")
        time.sleep(0.3)
        page.keyboard.press("Control+NumpadAdd")
        time.sleep(0.7)

        print("   -> Abrindo o relatório 'Ordem de entrega'...")
        try:
            relatorio_alvo = app_frame.get_by_text("Ordem de entrega", exact=True).first
            relatorio_alvo.scroll_into_view_if_needed()
            relatorio_alvo.dblclick(timeout=3000)
        except:
            print("   -> Fallback de Texto: Usando atalho Shift+F10 duplo...")
            page.keyboard.down("Shift")
            page.keyboard.press("F10")
            time.sleep(0.2)
            page.keyboard.press("F10")
            page.keyboard.up("Shift")

        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(0.8)
        # -------------------------------------------------------------------

        print(f"[Robô Ordem Entrega] 2. Usando arquivo selecionado: {os.path.basename(caminho_excel)}")
        
        qtd_registros = preparar_dados_area_transferencia(caminho_excel)
        print(f"   -> TOTAL: {qtd_registros} documentos copiados para a Área de Transferência!")

        print("[Robô Ordem Entrega] 3. Upload Clipboard -> SAP...")
        try:
            app_frame.locator(f'[id="{ID_BTN_MULT_SELECTION}"]').click(timeout=10000)
        except:
            app_frame.locator('div[title="Seleção múltipla"]').click()
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(0.8)

        try:
            app_frame.locator(f'[id="{ID_BTN_UPLOAD_CLIPBOARD}"]').click(timeout=10000)
        except:
            app_frame.locator('div[title="Upload do clipboard (Shift+F12)"]').click()
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(0.8)

        print("[Robô Ordem Entrega] 4. Executando Consultas (F8)...")
        page.keyboard.press("F8")
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(0.8)
        page.keyboard.press("F8") # Confirma consulta principal
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(1.5)

        print("[Robô Ordem Entrega] 5. Selecionando itens e descendo o nível...")
        try:
            app_frame.locator('div[acf="SELCOLTOGGLE"]').first.click(timeout=15000)
        except:
            app_frame.locator('div[title*="linhas possíveis"]').first.click()
        time.sleep(0.5)

        app_frame.locator('div[title="Item de ordem de entrega"]').click()
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(1)

        print("[Robô Ordem Entrega] 6. Aplicando Layout...")
        app_frame.locator('div[id^="_MB_VARIANT"][id$="-sec"]').last.click()
        time.sleep(0.8)
        
        try: app_frame.get_by_text("Selecionar layout", exact=False).last.click(timeout=3000)
        except: page.get_by_text("Selecionar layout", exact=False).last.click(timeout=3000)
        
        nome_layout = "Validação de remessas para cortes"
        try:
            item = app_frame.get_by_text(nome_layout, exact=True).first
            item.wait_for(state="visible", timeout=15000)
            item.click()
        except:
            app_frame.locator(f'span:has-text("{nome_layout}")').first.click(force=True)
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(1)

        print("[Robô Ordem Entrega] 7. Exportando arquivo...")
        btn_exportar = app_frame.locator('div[id^="_MB_EXPORT"][title="Exportar"]').last
        btn_exportar.wait_for(state="visible", timeout=15000)
        btn_exportar.click()
        time.sleep(1.5)
        
        try: app_frame.get_by_text("Planilha eletrônica", exact=False).last.click(timeout=3000)
        except: page.get_by_text("Planilha eletrônica", exact=False).last.click(timeout=3000)

        print("[Robô Ordem Entrega] 8. Resolvendo Popups de Exportação...")
        popup_sap = app_frame.locator('[role="dialog"], .urPW').last
        popup_sap.wait_for(state="visible", timeout=15000)
        time.sleep(1)
        page.keyboard.press("Shift+F8")
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(2)

        print("   -> Interceptando download...")
        with page.expect_download(timeout=120000) as download_info:
            app_frame.locator('[id="UpDownDialogChoose"]').wait_for(state="attached", timeout=15000)
            page.keyboard.press("Control+Enter")
            time.sleep(1)
            page.keyboard.press("Enter") 

        # ================= INÍCIO DA PARTE 9 ATUALIZADA =================
        print("[Robô Ordem Entrega] 9. Convertendo arquivo para CSV...")
        caminho_xlsx_temp = os.path.join(DIR_SALVAR, "atendimento_temp.xlsx")
        caminho_csv_final = os.path.join(DIR_SALVAR, "atendimento_skus.csv")
        
        if not os.path.exists(DIR_SALVAR): os.makedirs(DIR_SALVAR)
        
        try:
            if os.path.exists(caminho_xlsx_temp): os.remove(caminho_xlsx_temp)
            if os.path.exists(caminho_csv_final): os.remove(caminho_csv_final)
        except PermissionError:
            raise Exception(f"O arquivo '{caminho_csv_final}' está ABERTO no Excel! Feche-o e tente novamente.")
        
        download_info.value.save_as(caminho_xlsx_temp)

        # === INÍCIO AUDITORIA (CÓPIA PARA HISTÓRICO) ===
        if not os.path.exists(DIR_HISTORICO_BASES): os.makedirs(DIR_HISTORICO_BASES)
        
        nome_historico = f"Base_OrdemEntrega_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        
        caminho_hist = os.path.join(DIR_HISTORICO_BASES, nome_historico)
        shutil.copy(caminho_xlsx_temp, caminho_hist)
        print(f"   -> Cópia de auditoria salva em: {nome_historico}")
        # === FIM AUDITORIA ===
        
        try:
            print("   -> Lendo dados do SAP...")
            try:
                df = pd.read_excel(caminho_xlsx_temp, engine="openpyxl", dtype=str)
            except Exception as e_xl:
                print("   -> Formato XLSX padrão rejeitado pelo SAP. Lendo em modo de Tabela (HTML)...")
                df = pd.read_html(caminho_xlsx_temp)[0]
                df = df.astype(str) 
                
            df.to_csv(caminho_csv_final, index=False, encoding='utf-8-sig')
            
            print(f"✅ SUCESSO ABSOLUTO! Relatório Ordem de Entrega salvo em:\n   {caminho_csv_final}")
            os.remove(caminho_xlsx_temp) 
            
        except Exception as e:
            print(f"❌ Erro crítico ao converter o arquivo do SAP: {e}")
            raise e

        time.sleep(1)

    except Exception as e:
        print(f"\n❌ Erro na execução do Robô Ordem de Entrega: {e}")
        raise e
