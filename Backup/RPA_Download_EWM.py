import os
import time
import subprocess
import socket
from datetime import datetime, timedelta
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

# ================= CONFIGURAÇÕES =================
URL_SAP = "https://ewmprd.sap.grupoboticario.digital/sap/bc/ui2/flp/FioriLaunchpad.html?sap-client=200#Shell-home"
CAMINHO_SALVAR = r"U:\Drives compartilhados\CD PR - CGS\Dados\Pedidos com Remessa e TU"
DATA_INICIO_VARREDURA = datetime(2026, 1, 1)
DIAS_RETROATIVOS_ATUALIZACAO = 10

PORTA_DEBUG = "9222"
DIR_PERFIL_CHROME = r"C:\ChromeProfile_RPA_SAP" 

# --- XPATHS / IDs (Base) ---
XPATH_BOTAO_EXECUTAR = "/html/body/table/tbody/tr/td/div/div/div/div[11]/div/footer/div[1]/div/div/div[1]/span[3]/div"
XPATH_BOTAO_OK = "/html/body/table/tbody/tr/td/div/div/div[2]/footer/div[1]/div"
XPATH_ARVORE_ITEM = "/html/body/table/tbody/tr/td/div/form/div/div[4]/div/div/div/table/tbody/tr/td[1]/div/div/div/div/div/table/tbody[1]/tr/td/div/div[2]/table/tbody/tr[5]/td/table/tbody/tr/td[3]/div/table/tbody/tr/td[3]/div/span/span"
ID_ARVORE_TECNICO = "tree#C121#5#1#1#i"

# --- NOVOS SELETORES DE DATA/HORA (Data de criação) ---
SELETOR_DATA_INICIAL = 'input[id$=":::42:34"]'
SELETOR_HORA_INICIAL = 'input[id$=":::42:45"]'
SELETOR_DATA_FINAL   = 'input[id$=":::42:62"]'
SELETOR_HORA_FINAL   = 'input[id$=":::42:73"]'


# ================= FUNÇÕES AUXILIARES =================

def garantir_navegador_aberto():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = sock.connect_ex(('127.0.0.1', int(PORTA_DEBUG)))
    sock.close()
    if result == 0: return True
    
    print(f"Iniciando Chrome na porta {PORTA_DEBUG}...")
    caminho_chrome = encontrar_executavel_chrome()
    if not caminho_chrome: raise Exception("Chrome não encontrado.")

    cmd = [
        caminho_chrome,
        f"--remote-debugging-port={PORTA_DEBUG}",
        f"--user-data-dir={DIR_PERFIL_CHROME}",
        "--start-maximized",
        "--no-default-browser-check",
        "--no-first-run"
    ]
    subprocess.Popen(cmd)
    time.sleep(5)
    return True

def encontrar_executavel_chrome():
    caminhos = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expanduser(r"~\AppData\Local\Google\Chrome\Application\chrome.exe")
    ]
    for c in caminhos:
        if os.path.exists(c): return c
    return None

def aguardar_carregamento_sap(contexto):
    selector_id = '[id="ur-loading-box"]'
    print(" -> Verificando status de carregamento...")
    
    try:
        if contexto.locator(selector_id).count() > 0:
            contexto.locator(selector_id).wait_for(state="visible", timeout=5000)
    except:
        if not contexto.locator(selector_id).is_visible():
            print("   [Nenhum loading longo detectado, seguindo...]")
            return

    print("   [Loading detectado! Entrando em modo de espera longa...]")
    tempo_limite = datetime.now() + timedelta(minutes=60)
    
    while datetime.now() < tempo_limite:
        try:
            visivel = contexto.locator(selector_id).is_visible()
            if not visivel:
                print("   [Processamento concluído!]")
                break
            time.sleep(2)
        except Exception as e:
            print(f"   [Aviso no loop de espera: {e}]")
            time.sleep(2)

    time.sleep(2)

def obter_contexto_sap(page):
    seletores = ["iframe[id*='application']", "iframe[id*='canvas']"]
    for sel in seletores:
        if page.locator(sel).count() > 0:
            return page.frame_locator(sel)
    return page

def limpar_e_preencher_seletor(contexto, seletor, valor):
    """Função genérica para preencher campos buscando via CSS Selector"""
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

def limpar_e_preencher(contexto, id_selector, valor):
    # Mantém a função antiga para os seletores que não mudaram (E001 e SAP)
    return limpar_e_preencher_seletor(contexto, f'[id="{id_selector}"]', valor)

def clicar_item_arvore_forca_bruta(contexto, texto_item, id_tecnico, xpath_usuario):
    print(f"Reiniciando filtro via Árvore...")
    
    try:
        loc_xpath = contexto.locator(f"xpath={xpath_usuario}")
        if loc_xpath.count() > 0:
            print(" -> Clicando via XPath...")
            loc_xpath.scroll_into_view_if_needed()
            loc_xpath.click()
            time.sleep(0.5)
            loc_xpath.dblclick()
            return True
    except: pass

    try:
        el = contexto.get_by_text(texto_item, exact=True)
        if el.count() > 0:
            print(" -> Clicando via Texto...")
            el.scroll_into_view_if_needed()
            el.click()
            time.sleep(0.5)
            el.dblclick()
            return True
    except: pass
    
    try:
        loc_id = contexto.locator(f'[id="{id_tecnico}"]')
        if loc_id.count() > 0:
            print(" -> Clicando via ID...")
            loc_id.dblclick()
            return True
    except: pass

    print(" -> Tentando injeção de JS no elemento...")
    try:
        target_loc = contexto.locator(f'[id="{id_tecnico}"]')
        if target_loc.count() == 0:
            target_loc = contexto.locator(f"xpath={xpath_usuario}")
        
        if target_loc.count() > 0:
            target_loc.evaluate("element => element.click()")
            time.sleep(0.2)
            target_loc.evaluate("""element => { 
                var ev = new MouseEvent('dblclick', {
                    'view': window, 
                    'bubbles': true, 
                    'cancelable': true
                });
                element.dispatchEvent(ev);
            }""")
            return True
    except Exception as e:
        print(f"Erro na injeção JS: {e}")
    
    return False

def verificar_necessidade_download(data_alvo):
    nome_arquivo = f"Pedidos_CGS {data_alvo.strftime('%d.%m.%Y')}.xlsx"
    caminho_completo = os.path.join(CAMINHO_SALVAR, nome_arquivo)
    if not os.path.exists(caminho_completo): return True, nome_arquivo
    diferenca = (datetime.now() - data_alvo).days
    if diferenca <= DIAS_RETROATIVOS_ATUALIZACAO: return True, nome_arquivo
    return False, nome_arquivo

# ================= FLUXO PRINCIPAL =================

def run():
    try:
        garantir_navegador_aberto()
    except Exception as e:
        print(f"Erro: {e}")
        return

    with sync_playwright() as p:
        browser = None
        try:
            browser = p.chromium.connect_over_cdp(f"http://localhost:{PORTA_DEBUG}")
            context = browser.contexts[0]
            
            page = context.new_page() 
            page.bring_to_front()     
            
            print(f"Acessando SAP na nova aba ativa...")
            page.goto(URL_SAP)

            # 1. Tile Inicial
            try:
                page.wait_for_selector('[id="__content1"]', state="visible", timeout=60000)
                page.click('[id="__content1"]')
            except: pass
            
            time.sleep(5)
            app_frame = obter_contexto_sap(page)
            aguardar_carregamento_sap(app_frame)

            # 2. Configuração Inicial
            print("Configurando ambiente inicial...")
            try:
                loc_deposito = app_frame.locator('[id="M1:46:::0:34"]')
                
                if loc_deposito.is_visible(timeout=5000):
                    print("Preenchendo Depósito: E001")
                    limpar_e_preencher(app_frame, "M1:46:::0:34", "E001")
                    time.sleep(0.5)
                    loc_deposito.click()
                    page.keyboard.press("Enter") 
                    aguardar_carregamento_sap(app_frame)
                    
                    print("Preenchendo Monitor: SAP")
                    loc_monitor = app_frame.locator('[id="M1:46:::1:34"]')
                    loc_monitor.wait_for(state="visible", timeout=10000)
                    
                    limpar_e_preencher(app_frame, "M1:46:::1:34", "SAP")
                    time.sleep(0.5)
                    loc_monitor.click()
                    page.keyboard.press("Enter") 
                    aguardar_carregamento_sap(app_frame)
                    
                    print("Confirmando entrada (F8)...")
                    try:
                        btn_exec = app_frame.locator('[id="M1:50::btn[8]"]')
                        if btn_exec.is_visible(timeout=2000):
                            btn_exec.click()
                        else:
                            page.keyboard.press("F8")
                    except:
                        page.keyboard.press("F8")
                        
                    aguardar_carregamento_sap(app_frame)
            except Exception as e:
                print(f"Erro na configuração inicial (pode já estar preenchido): {e}")

            # 3. LOOP DIA A DIA
            data_atual = DATA_INICIO_VARREDURA
            data_hoje = datetime.now()

            while data_atual <= data_hoje:
                precisa, nome_arq = verificar_necessidade_download(data_atual)
                str_data = data_atual.strftime("%d.%m.%Y")
                
                if precisa:
                    print(f"\n>>> INICIANDO: {str_data}")
                    
                    if not clicar_item_arvore_forca_bruta(app_frame, "Ordem de entrega", ID_ARVORE_TECNICO, XPATH_ARVORE_ITEM):
                        print("ALERTA: Falha na árvore. Tentando recuperar frame...")
                        app_frame = obter_contexto_sap(page)
                        clicar_item_arvore_forca_bruta(app_frame, "Ordem de entrega", ID_ARVORE_TECNICO, XPATH_ARVORE_ITEM)

                    try:
                        print("2. Aguardando parâmetros...")
                        
                        # --- ROLAGEM CORRIGIDA VIA JAVASCRIPT ---
                        print(" -> Rolando a página interna do SAP...")
                        try:
                            scroll_area = app_frame.locator('div[lsscrl="true"]').last
                            if scroll_area.count() > 0:
                                scroll_area.hover()
                                page.mouse.wheel(0, 3000)
                                time.sleep(0.5)
                                scroll_area.evaluate("el => el.scrollTop = el.scrollHeight")
                                time.sleep(1.5)
                            else:
                                print("   [Aviso: Contêiner de rolagem do popup não localizado.]")
                        except Exception as e:
                            print(f"Aviso no scroll: {e}")

                        print(" -> Preenchendo Datas e Horas de Criação...")
                        
                        input_data = app_frame.locator(SELETOR_DATA_INICIAL)
                        input_data.wait_for(state="attached", timeout=20000)
                        
                        limpar_e_preencher_seletor(app_frame, SELETOR_DATA_INICIAL, str_data)
                        limpar_e_preencher_seletor(app_frame, SELETOR_HORA_INICIAL, "00:00:00")
                        limpar_e_preencher_seletor(app_frame, SELETOR_DATA_FINAL, str_data)
                        limpar_e_preencher_seletor(app_frame, SELETOR_HORA_FINAL, "23:59:59")
                        
                        print("3. Executando consulta...")
                        executou = False
                        try:
                            if app_frame.locator(f"xpath={XPATH_BOTAO_EXECUTAR}").is_visible(timeout=2000):
                                app_frame.locator(f"xpath={XPATH_BOTAO_EXECUTAR}").click()
                                executou = True
                        except: pass
                        if not executou: page.keyboard.press("F8")
                        
                        aguardar_carregamento_sap(app_frame)

                        print("4. Verificando resultados e Exportando...")
                        botao_exportar = None
                        
                        # 1. Localiza e Clica no Botão de Exportar da Tabela
                        try:
                            loc_css = app_frame.locator('div[id^="_MB_EXPORT"][title="Exportar"]')
                            loc_css.wait_for(state="visible", timeout=10000)
                            botao_exportar = loc_css
                        except:
                            try:
                                xpath_gigante = "/html/body/table/tbody/tr/td/div/form/div/div[4]/div/div/div/table/tbody/tr/td[3]/div/div/div/div/table/tbody/tr[1]/td/div/div/div/table/thead/tr[3]/th/div/div/div[1]/span[23]/div"
                                loc_xpath = app_frame.locator(f"xpath={xpath_gigante}")
                                loc_xpath.wait_for(state="visible", timeout=5000)
                                botao_exportar = loc_xpath
                            except Exception as e: 
                                print(f"Não achou o botão de exportar: {e}")

                        if botao_exportar:
                            print(" -> Botão Exportar encontrado. Clicando...")
                            botao_exportar.click()
                            time.sleep(1) 
                            
                            # 2. Clica na opção "Planilha eletrônica"
                            try:
                                print(" -> Buscando opção de planilha...")
                                try:
                                    app_frame.get_by_text("Planilha eletrônica", exact=True).click(timeout=3000)
                                except:
                                    page.get_by_text("Planilha eletrônica", exact=True).click(timeout=3000)
                            except:
                                print(" -> Fallback: Usando setas do teclado para selecionar exportação...")
                                page.keyboard.press("ArrowDown")
                                page.keyboard.press("Enter")

                            # 3. Gerencia os Dois Pop-ups em Cascata e Captura o Download
                            print(" -> Aguardando os pop-ups de confirmação do SAP...")
                            with page.expect_download(timeout=180000) as download_info:
                                
                                # === POP-UP 1: Botão "Exportar para..." ===
                                try:
                                    btn_exportar_para = app_frame.locator('div[title="Exportar dados (Shift+F8)"]')
                                    btn_exportar_para.wait_for(state="visible", timeout=15000)
                                    print("   [Pop-up 1] Botão 'Exportar para...' encontrado! Clicando...")
                                    btn_exportar_para.click(force=True)
                                except:
                                    print("   [Pop-up 1] Fallback: Usando atalho Shift+F8 ou Enter...")
                                    try:
                                        app_frame.get_by_text("Exportar para...", exact=True).click(timeout=2000)
                                    except:
                                        page.keyboard.press("Shift+F8")
                                
                                time.sleep(2)

                                # === POP-UP 2: Botão "OK" do Download ===
                                # --- NOVA LÓGICA ROBUSTA IMPLEMENTADA AQUI ---
                                clicado_ok = False
                                
                                # Tentativa 1: Localizar pelo ID exato, esperar anexar e forçar o clique
                                try:
                                    btn_ok = app_frame.locator('[id="UpDownDialogChoose"]')
                                    btn_ok.wait_for(state="attached", timeout=10000)
                                    print("   [Pop-up 2] Botão 'OK' encontrado no DOM...")
                                    # force=True ignora se o SAP jogar um overlay invisível por cima do botão
                                    btn_ok.click(force=True, timeout=5000) 
                                    print("   [Pop-up 2] Clique normal (forçado) executado!")
                                    clicado_ok = True
                                except Exception as e:
                                    print(f"   [Pop-up 2] Aviso na Tentativa 1: {e}")

                                # Tentativa 2: Clique Injetado via JavaScript
                                if not clicado_ok:
                                    print("   [Pop-up 2] Tentando clique profundo via JavaScript...")
                                    try:
                                        btn_ok = app_frame.locator('[id="UpDownDialogChoose"]')
                                        btn_ok.evaluate("el => el.click()")
                                        clicado_ok = True
                                    except Exception as e:
                                        print(f"   [Pop-up 2] Aviso na Tentativa 2: {e}")

                                # Tentativa 3: Pelo XPath do usuário com force=True
                                if not clicado_ok:
                                    try:
                                        btn_ok_xpath = app_frame.locator(f"xpath={XPATH_BOTAO_OK}")
                                        if btn_ok_xpath.is_visible(timeout=3000):
                                            btn_ok_xpath.click(force=True)
                                            clicado_ok = True
                                            print("   [Pop-up 2] Botão 'OK' clicado via XPath.")
                                    except:
                                        pass
                                
                                # Tentativa 4: Usando o Teclado garantindo que o iframe está focado
                                if not clicado_ok:
                                    print("   [Pop-up 2] Fallback final: Usando ENTER para confirmar o OK.")
                                    app_frame.locator("body").press("Enter")
                                    time.sleep(0.5)
                                    page.keyboard.press("Enter")

                            # 4. Salva o arquivo capturado
                            download = download_info.value
                            dest = os.path.join(CAMINHO_SALVAR, nome_arq)
                            if os.path.exists(dest): os.remove(dest)
                            download.save_as(dest)
                            print(f"Sucesso: {nome_arq} salvo na pasta destino.")
                            time.sleep(2)
                        else:
                            print("Nenhum dado para exportar neste dia.")
                            time.sleep(2)

                    except Exception as e:
                        print(f"Erro no dia {str_data}: {e}")

                else:
                    print(f"Pulado: {str_data}")

                data_atual += timedelta(days=1)

            print("Processo finalizado.")
            
            print("Encerrando o navegador...")
            try:
                cdp_session = context.new_cdp_session(page)
                cdp_session.send("Browser.close")
            except Exception as cdp_error:
                print(f"Aviso ao tentar fechar o Chrome: {cdp_error}")

        except Exception as e:
            print(f"Erro Fatal: {e}")
            
        finally:
            if browser:
                try:
                    browser.disconnect()
                except: pass

if __name__ == "__main__":
    run()