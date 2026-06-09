import os
import time
import glob
import pandas as pd
import pyperclip
from datetime import datetime, timedelta
from playwright.sync_api import sync_playwright

# ================= CONFIGURAÇÕES =================
MODO_OCULTO = False  
DIR_PERFIL = r"C:\temp\PerfilBotFiori"
URL_HOME = "https://ewmprd.sap.grupoboticario.digital/sap/bc/ui2/flp/FioriLaunchpad.html?sap-client=200#Shell-home"

DIR_ATENDIMENTOS = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque\Atendimentos"

# --- SELETORES ---
ID_ARVORE_TECNICO = "tree#C121#5#1#1#i"
XPATH_ARVORE_ITEM = "/html/body/table/tbody/tr/td/div/form/div/div[4]/div/div/div/table/tbody/tr/td[1]/div/div/div/div/div/table/tbody[1]/tr/td/div/div[2]/table/tbody/tr[5]/td/table/tbody/tr/td[3]/div/table/tbody/tr/td[3]/div/span/span"

ID_BTN_MULT_SELECTION = "M1:46:::1:78"
ID_BTN_UPLOAD_CLIPBOARD = "M2:48::btn[24]"

# ================= FUNÇÕES DE INFRAESTRUTURA =================

def iniciar_navegador(p):
    args_navegador = ["--disable-gpu", "--disable-blink-features=AutomationControlled"]
    if MODO_OCULTO:
        args_navegador.append("--window-position=-32000,-32000")
        
    user_agent_edge = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36 Edg/122.0.0.0"

    print(f"Iniciando navegador (Oculto: {MODO_OCULTO})...")
    context = p.chromium.launch_persistent_context(
        user_data_dir=DIR_PERFIL,
        headless=False,
        channel="msedge", 
        user_agent=user_agent_edge,
        args=args_navegador,
        viewport={'width': 1920, 'height': 1080}
    )
    context.grant_permissions(["clipboard-read", "clipboard-write"])
    return context

def obter_contexto_sap(page):
    seletores = ["iframe[id*='application']", "iframe[id*='canvas']"]
    for sel in seletores:
        if page.locator(sel).count() > 0:
            return page.frame_locator(sel)
    return page

def aguardar_carregamento_sap(contexto):
    selector_id = '[id="ur-loading-box"]'
    try:
        if contexto.locator(selector_id).count() > 0:
            contexto.locator(selector_id).wait_for(state="visible", timeout=3000)
    except:
        if not contexto.locator(selector_id).is_visible():
            return

    tempo_limite = datetime.now() + timedelta(minutes=5)
    while datetime.now() < tempo_limite:
        try:
            if not contexto.locator(selector_id).is_visible():
                break
            time.sleep(1)
        except: time.sleep(1)
    time.sleep(1)

def limpar_e_preencher_seletor(contexto, seletor, valor):
    loc = contexto.locator(seletor)
    try:
        loc.wait_for(state="attached", timeout=10000)
        loc.scroll_into_view_if_needed() 
        loc.wait_for(state="visible", timeout=5000) 
        loc.click(force=True)
        time.sleep(0.1)
        loc.press("Control+A")
        loc.press("Delete")
        loc.fill(str(valor))
        return True
    except Exception as e:
        print(f"Erro ao tentar preencher o seletor {seletor}: {e}")
        return False

def clicar_item_arvore_forca_bruta(contexto, texto_item, id_tecnico, xpath_usuario):
    """Função robusta do seu script anterior para abrir itens da árvore do SAP."""
    try:
        el = contexto.get_by_text(texto_item, exact=True)
        if el.count() > 0:
            el.scroll_into_view_if_needed()
            el.click()
            time.sleep(0.5)
            el.dblclick()
            return True
    except: pass
    
    try:
        loc_id = contexto.locator(f'[id="{id_tecnico}"]')
        if loc_id.count() > 0:
            loc_id.dblclick()
            return True
    except: pass
    return False

# ================= FUNÇÕES DE DADOS =================

def obter_ultimo_arquivo_excel(diretorio):
    """Busca o arquivo .xlsx mais recente na pasta especificada."""
    arquivos = glob.glob(os.path.join(diretorio, "*.xlsx"))
    if not arquivos:
        raise Exception(f"Nenhum arquivo Excel encontrado na pasta: {diretorio}")
    
    arquivo_mais_recente = max(arquivos, key=os.path.getmtime)
    return arquivo_mais_recente

def preparar_dados_area_transferencia(caminho_arquivo):
    """Lê a Coluna E (índice 4) a partir da Linha 3 (índice 2) e joga na Área de Transferência."""
    print(f"   Lendo arquivo: {os.path.basename(caminho_arquivo)}")
    
    # header=None garante que o Pandas não vai 'comer' a primeira linha como cabeçalho
    df = pd.read_excel(caminho_arquivo, header=None)
    
    # .iloc[linhas, colunas] -> [2:, 4] pega da linha 3 até o fim, na coluna E
    valores = df.iloc[2:, 4].dropna().astype(str).tolist()
    
    # Limpa espaços em branco e remove valores vazios
    valores = [v.strip() for v in valores if v.strip() and v.strip() != 'nan']
    
    if not valores:
        raise Exception("Nenhum dado válido encontrado na Coluna E, a partir da linha 3.")
    
    # Junta os valores com quebra de linha (formato que o SAP entende na área de transferência)
    texto_para_copiar = "\n".join(valores)
    pyperclip.copy(texto_para_copiar)
    
    return len(valores)

# ================= FLUXO PRINCIPAL =================

def run():
    with sync_playwright() as p:
        context = iniciar_navegador(p)
        page = context.pages[0] if context.pages else context.new_page()
        
        try:
            print("1. Acessando Home do SAP Fiori...")
            page.goto(URL_HOME, wait_until="commit", timeout=60000)
            time.sleep(5)
            
            try:
                page.wait_for_selector('[id="__content1"]', state="visible", timeout=15000)
                page.click('[id="__content1"]')
            except: pass
            
            time.sleep(5)
            app_frame = obter_contexto_sap(page)
            aguardar_carregamento_sap(app_frame)

            print("2. Verificando Dados Iniciais (Depósito e Monitor)...")
            loc_deposito = app_frame.locator('[id="M1:46:::0:34"]')
            if loc_deposito.is_visible(timeout=5000):
                limpar_e_preencher_seletor(app_frame, '[id="M1:46:::0:34"]', "E001")
                time.sleep(0.5)
                loc_deposito.click()
                page.keyboard.press("Enter") 
                aguardar_carregamento_sap(app_frame)
                
                limpar_e_preencher_seletor(app_frame, '[id="M1:46:::1:34"]', "SAP")
                time.sleep(0.5)
                app_frame.locator('[id="M1:46:::1:34"]').click()
                page.keyboard.press("Enter") 
                aguardar_carregamento_sap(app_frame)
                
                try:
                    btn_exec = app_frame.locator('[id="M1:50::btn[8]"]')
                    if btn_exec.is_visible(timeout=2000):
                        btn_exec.click()
                    else:
                        page.keyboard.press("F8")
                except: page.keyboard.press("F8")
                aguardar_carregamento_sap(app_frame)

            print("3. Abrindo 'Ordem de entrega' na árvore...")
            clicar_item_arvore_forca_bruta(app_frame, "Ordem de entrega", ID_ARVORE_TECNICO, XPATH_ARVORE_ITEM)
            aguardar_carregamento_sap(app_frame)
            time.sleep(2)

            print("4. Lendo Excel e enviando para a Área de Transferência...")
            caminho_excel = obter_ultimo_arquivo_excel(DIR_ATENDIMENTOS)
            qtd_registros = preparar_dados_area_transferencia(caminho_excel)
            print(f"   -> Sucesso: {qtd_registros} documentos copiados para a área de transferência!")

            print("5. Abrindo 'Seleção Múltipla'...")
            # Usa o ID como primeira opção, e o title do HTML fornecido como fallback
            try:
                btn_mult_sel = app_frame.locator(f'[id="{ID_BTN_MULT_SELECTION}"]')
                btn_mult_sel.wait_for(state="visible", timeout=10000)
                btn_mult_sel.click()
            except:
                print("   -> ID falhou, tentando clique via 'title'...")
                app_frame.locator('div[title="Seleção múltipla"]').click()
            
            aguardar_carregamento_sap(app_frame)
            time.sleep(1.5) # Pausa dramática para o SAP renderizar o popup

            print("6. Executando 'Upload do Clipboard' no SAP...")
            try:
                btn_upload = app_frame.locator(f'[id="{ID_BTN_UPLOAD_CLIPBOARD}"]')
                btn_upload.wait_for(state="visible", timeout=10000)
                btn_upload.click()
            except:
                print("   -> ID de upload falhou, tentando via 'title'...")
                app_frame.locator('div[title="Upload do clipboard (Shift+F12)"]').click()
            
            aguardar_carregamento_sap(app_frame)
            time.sleep(1.5)

            print("7. Confirmando a transferência (Apertando F8)...")
            page.keyboard.press("F8")
            aguardar_carregamento_sap(app_frame)
            time.sleep(3)

            print("8. Executando a Consulta Principal (F8)...")
            page.keyboard.press("F8")
            aguardar_carregamento_sap(app_frame)
            time.sleep(2)

            print("9. Clicando em 'Selecionar Todos'...")
            try:
                chk_selecionar_todos = app_frame.locator('div[acf="SELCOLTOGGLE"]').first
                chk_selecionar_todos.wait_for(state="visible", timeout=15000)
                chk_selecionar_todos.click()
            except Exception as e:
                print("   -> Falha ao encontrar Selecionar Todos. Tentando via title...")
                app_frame.locator('div[title*="linhas possíveis"]').first.click()
            
            time.sleep(1)

            print("10. Clicando no botão 'Item OEn' (Item de ordem de entrega)...")
            btn_item_oen = app_frame.locator('div[title="Item de ordem de entrega"]')
            btn_item_oen.wait_for(state="visible", timeout=10000)
            btn_item_oen.click()
            
            aguardar_carregamento_sap(app_frame)
            time.sleep(2)

            print("11. Abrindo dropdown de Layout da tela de Itens (Inferior)...")
            seletor_seta_layout = 'div[id^="_MB_VARIANT"][id$="-sec"]'
            btn_seta_layout = app_frame.locator(seletor_seta_layout).last 
            
            btn_seta_layout.scroll_into_view_if_needed() 
            btn_seta_layout.wait_for(state="visible", timeout=10000)
            btn_seta_layout.click()
            time.sleep(1.5) # Pausa para o menu flutuante aparecer
            
            print("12. Clicando em 'Selecionar Layout...'...")
            try:
                app_frame.get_by_text("Selecionar layout", exact=False).last.click(timeout=3000)
            except:
                print("   -> Fallback: Procurando menu fora do iframe principal...")
                page.get_by_text("Selecionar layout", exact=False).last.click(timeout=3000)
            
            aguardar_carregamento_sap(app_frame)

            print("13. Selecionando o layout desejado na janela popup...")
            nome_layout = "Validação de remessas para cortes"

            try:
                item_layout = app_frame.get_by_text(nome_layout, exact=True).first
                
                item_layout.wait_for(state="visible", timeout=15000)
                
                item_layout.scroll_into_view_if_needed()
                time.sleep(0.5) #
                
                print(f"   -> Clicando em: '{nome_layout}'")
                item_layout.click()
                
            except Exception as e:
                print("   -> Fallback: Texto exato falhou, tentando busca aproximada com clique forçado...")
                app_frame.locator(f'span:has-text("{nome_layout}")').first.click(force=True)

            aguardar_carregamento_sap(app_frame)
            time.sleep(2)

            print("\n🚀 Layout aplicado com sucesso!")

            print("14. Abrindo menu de Exportação da tela de Itens (Inferior)...")
            seletor_btn_exportar = 'div[id^="_MB_EXPORT"][title="Exportar"]'
            btn_exportar = app_frame.locator(seletor_btn_exportar).last
            
            btn_exportar.scroll_into_view_if_needed()
            btn_exportar.wait_for(state="visible", timeout=10000)
            btn_exportar.click()
            time.sleep(1.5) 
            
            print("15. Selecionando 'Planilha eletrônica'...")
            try:
                app_frame.get_by_text("Planilha eletrônica", exact=False).last.click(timeout=3000)
            except:
                print("   -> Fallback: Procurando opção fora do iframe principal...")
                page.get_by_text("Planilha eletrônica", exact=False).last.click(timeout=3000)
                
            time.sleep(2) 
            # ================= ÁREA DE DOWNLOAD E POP-UPS =================
            
            print("17. Aguardando o 1º Pop-up (Formato da Planilha)...")
            # Procura por qualquer elemento que seja uma janela de pop-up do SAP
            popup_sap = app_frame.locator('[role="dialog"], .urPW').last
            popup_sap.wait_for(state="visible", timeout=15000)
            time.sleep(1) # Pausa rápida para o SAP focar na janela
            
            print("   -> Confirmando 1º Pop-up (Shift + F8)...")
            page.keyboard.press("Shift+F8")
            
            aguardar_carregamento_sap(app_frame)
            time.sleep(2)

            print("18. Aguardando o 2º Pop-up e interceptando o Download...")
            # Prepara o Playwright para "agarrar" o arquivo que vai descer
            with page.expect_download(timeout=120000) as download_info:
                
                # Aguarda a segunda janela aparecer
                popup_sap.wait_for(state="visible", timeout=15000)
                time.sleep(1)
                
                print("   -> Confirmando 2º Pop-up (Ctrl + Enter)...")
                page.keyboard.press("Control+Enter")
                
                # Um pequeno fallback caso o SAP dê um "soluço" e perca o foco
                time.sleep(1)
                page.keyboard.press("Enter") 

            print("19. Download interceptado! Configurando pastas...")
            download = download_info.value
            
            caminho_salvar_dir = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque"
            caminho_xlsx_temp = os.path.join(caminho_salvar_dir, "atendimento_temp.xlsx")
            caminho_csv_final = os.path.join(caminho_salvar_dir, "atendimento_skus.csv")
            
            # Garante que a pasta existe no Windows
            if not os.path.exists(caminho_salvar_dir):
                os.makedirs(caminho_salvar_dir)
                
            # Remove arquivos antigos se existirem para evitar conflito
            if os.path.exists(caminho_xlsx_temp): os.remove(caminho_xlsx_temp)
            if os.path.exists(caminho_csv_final): os.remove(caminho_csv_final)
            
            # Salva o arquivo original que desceu do SAP
            download.save_as(caminho_xlsx_temp)
            print(f"   -> Arquivo XLSX salvo temporariamente em: {caminho_xlsx_temp}")
            
            # ================= CONVERSÃO PARA CSV =================
            print("20. Convertendo XLSX para CSV...")
            try:
                # Lê a planilha baixada
                df = pd.read_excel(caminho_xlsx_temp, engine="openpyxl")
                
                # Salva como CSV (utf-8-sig garante que acentos fiquem corretos no Excel brasileiro)
                df.to_csv(caminho_csv_final, index=False, encoding='utf-8-sig')
                
                print(f"\n✅ SUCESSO ABSOLUTO! Arquivo final gerado em:\n{caminho_csv_final}")
                
                # Opcional: Apaga o XLSX temporário para deixar a rede limpa
                os.remove(caminho_xlsx_temp)
                
            except Exception as e:
                print(f"❌ Erro ao converter a planilha para CSV: {e}")

            time.sleep(5) # Pausa final antes de fechar o navegador

        except Exception as e:
            print(f"\n❌ Erro na execução: {e}")
            if MODO_OCULTO:
                page.screenshot(path="erro_selecao_multipla.png", full_page=True)
        finally:
            print("Encerrando o contexto...")
            context.close()

if __name__ == "__main__":
    run()