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

# ================= CONFIGURAÇÕES ESPECÍFICAS =================
DIR_ATENDIMENTOS = r"U:\Drives compartilhados\CD PR - CGS\Atendimentos"
DIR_SALVAR = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque"

ID_ARVORE_TECNICO = "tree#C121#5#1#1#i"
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
    
    # Lê TODAS as abas do Excel. O parâmetro sheet_name=None retorna um dicionário {nome_da_aba: DataFrame}
    # dtype=str garante que o Pandas não modifique os números (ex: convertendo pra float)
    todas_abas = pd.read_excel(caminho_arquivo, sheet_name=None, header=None, dtype=str)
    
    remessas_encontradas = set() # O 'set' impede que remessas repetidas sejam copiadas duas vezes
    
    # Nossa regra de ouro via Regex: ^ = Começa com, 9 = número 9, \d{8} = mais 8 dígitos, $ = Fim da string.
    padrao_remessa = re.compile(r'^9\d{8}$') 
    
    for nome_aba, df in todas_abas.items():
        print(f"      - Escaneando a aba: '{nome_aba}'...")
        coluna_remessa = None
        
        # Varre as colunas buscando o padrão matemático
        for col in df.columns:
            # Pega uma amostra das primeiras 10 linhas da coluna atual, limpando vazios e espaços
            amostra = df[col].head(10).dropna().astype(str).str.strip()
            
            # Verifica se pelo menos ALGUM valor da amostra é uma remessa válida
            if any(padrao_remessa.match(val) for val in amostra):
                coluna_remessa = col
                break # Achou a coluna certa, não precisa olhar o resto das colunas desta aba!
        
        if coluna_remessa is not None:
            # Pega a coluna inteira identificada
            valores_coluna = df[coluna_remessa].dropna().astype(str).str.strip()
            
            # Filtra apenas os valores que batem com o padrão (ignorando o título "Remessa S4", etc)
            valores_validos = [v for v in valores_coluna if padrao_remessa.match(v)]
            remessas_encontradas.update(valores_validos)
            print(f"         > Coluna inteligente identificada! {len(valores_validos)} remessas extraídas desta aba.")
        else:
            print(f"         > Nenhuma remessa encontrada nesta aba. Ignorando.")
    
    lista_remessas = list(remessas_encontradas)
    
    if not lista_remessas: 
        raise Exception("Nenhuma remessa válida encontrada em nenhuma aba do arquivo.")
    
    # Copia para o clipboard do Windows, pulando linha a linha (ideal para o Fiori)
    pyperclip.copy("\n".join(lista_remessas))
    return len(lista_remessas)

# ================= FLUXO PRINCIPAL DO ROBÔ =================

def executar(page, app_frame, caminho_excel, enviar_log):
    print = enviar_log
    print("\n[Robô Ordem Entrega] 1. Iniciando processo com a sessão do Orquestrador...")
    
    try:
        print("   -> Navegando para 'Ordem de entrega' na árvore...")
        
        # Como este é o 1º robô, a árvore ainda pode estar fechada. A função abaixo garante a abertura
        sap_infra.expandir_pasta_arvore(app_frame, "Estoque e posição no depósito")
        sap_infra.clicar_item_arvore_forca_bruta(app_frame, "Ordem de entrega", ID_ARVORE_TECNICO, "")
        
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(2)

        print("[Robô Ordem Entrega] 2. Escaneando Excel de Atendimentos...")
        caminho_excel = obter_ultimo_arquivo_excel(DIR_ATENDIMENTOS)
        
        # Chama a nossa nova função de extração em massa
        qtd_registros = preparar_dados_area_transferencia(caminho_excel)
        print(f"   -> TOTAL: {qtd_registros} documentos copiados para a Área de Transferência!")

        print("[Robô Ordem Entrega] 3. Upload Clipboard -> SAP...")
        try:
            app_frame.locator(f'[id="{ID_BTN_MULT_SELECTION}"]').click(timeout=10000)
        except:
            app_frame.locator('div[title="Seleção múltipla"]').click()
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(1.5) 

        try:
            app_frame.locator(f'[id="{ID_BTN_UPLOAD_CLIPBOARD}"]').click(timeout=10000)
        except:
            app_frame.locator('div[title="Upload do clipboard (Shift+F12)"]').click()
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(1.5)

        print("[Robô Ordem Entrega] 4. Executando Consultas (F8)...")
        page.keyboard.press("F8")
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(2)
        page.keyboard.press("F8") # Confirma consulta principal
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(3)

        print("[Robô Ordem Entrega] 5. Selecionando itens e descendo o nível...")
        try:
            app_frame.locator('div[acf="SELCOLTOGGLE"]').first.click(timeout=15000)
        except:
            app_frame.locator('div[title*="linhas possíveis"]').first.click()
        time.sleep(1)

        app_frame.locator('div[title="Item de ordem de entrega"]').click()
        sap_infra.aguardar_carregamento_sap(app_frame)
        time.sleep(2)

        print("[Robô Ordem Entrega] 6. Aplicando Layout...")
        app_frame.locator('div[id^="_MB_VARIANT"][id$="-sec"]').last.click()
        time.sleep(1.5)
        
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
        time.sleep(2)

        print("[Robô Ordem Entrega] 7. Exportando arquivo...")
        # Usa a mesma técnica imbatível de botão de exportação que usamos no Pickmap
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
        
        # 1. Blindagem contra Arquivo Aberto
        try:
            if os.path.exists(caminho_xlsx_temp): os.remove(caminho_xlsx_temp)
            if os.path.exists(caminho_csv_final): os.remove(caminho_csv_final)
        except PermissionError:
            raise Exception(f"O arquivo '{caminho_csv_final}' está ABERTO no Excel! Feche-o e tente novamente.")
        
        download_info.value.save_as(caminho_xlsx_temp)
        
        # 2. Blindagem contra Formato Fantasma do SAP
        try:
            print("   -> Lendo dados do SAP...")
            try:
                # TENTATIVA A: Ler como XLSX moderno estrito (engine openpyxl)
                # O dtype=str protege os zeros à esquerda (ex: 0100 não vira 100)
                df = pd.read_excel(caminho_xlsx_temp, engine="openpyxl", dtype=str)
            except Exception as e_xl:
                print("   -> Formato XLSX padrão rejeitado pelo SAP. Lendo em modo de Tabela (HTML)...")
                # TENTATIVA B: Ler como tabela HTML disfarçada de Excel
                df = pd.read_html(caminho_xlsx_temp)[0]
                df = df.astype(str) # Garante que tudo é texto
                
            # Salva o arquivo CSV final
            df.to_csv(caminho_csv_final, index=False, encoding='utf-8-sig')
            
            print(f"✅ SUCESSO ABSOLUTO! Relatório Ordem de Entrega salvo em:\n   {caminho_csv_final}")
            os.remove(caminho_xlsx_temp) # Faxina o temporário
            
        except Exception as e:
            print(f"❌ Erro crítico ao converter o arquivo do SAP: {e}")
            raise e

        time.sleep(3)
        # ================= FIM DA PARTE 9 ATUALIZADA =================

    except Exception as e:
        print(f"\n❌ Erro na execução do Robô Ordem de Entrega: {e}")
        raise e