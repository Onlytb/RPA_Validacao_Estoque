# ==========================================================
# ARQUIVO: sap_infra.py
# Propósito: Biblioteca comum para automações do SAP Fiori
# ==========================================================

import time
from datetime import datetime, timedelta

# ================= CONFIGURAÇÕES GERAIS =================
MODO_OCULTO = False  
DIR_PERFIL = r"C:\temp\PerfilBotFiori - Copia"
URL_HOME = "https://ewmprd.sap.grupoboticario.digital/sap/bc/ui2/flp/FioriLaunchpad.html?sap-client=200#Shell-home"

# ================= FUNÇÕES GERAIS DE NAVEGAÇÃO =================

def iniciar_navegador(p, sufixo_perfil=""):
    args_navegador = ["--disable-gpu", "--disable-blink-features=AutomationControlled"]
    if MODO_OCULTO:
        args_navegador.append("--window-position=-32000,-32000")
        
    user_agent_edge = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36 Edg/122.0.0.0"

    dir_perfil_final = DIR_PERFIL
    if sufixo_perfil:
        dir_perfil_final = f"{DIR_PERFIL}_{sufixo_perfil}"

    print(f"[Infra] Iniciando navegador (Oculto: {MODO_OCULTO}, Perfil: {dir_perfil_final})...")
    context = p.chromium.launch_persistent_context(
        user_data_dir=dir_perfil_final,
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
        if not contexto.locator(selector_id).is_visible(): return

    tempo_limite = datetime.now() + timedelta(minutes=5)
    while datetime.now() < tempo_limite:
        try:
            if not contexto.locator(selector_id).is_visible(): break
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
        print(f"[Infra] Erro ao preencher {seletor}: {e}")
        return False

def clicar_item_arvore_forca_bruta(contexto, texto_item, id_tecnico, xpath_usuario):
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

# ================= MACRO: ACESSO INICIAL =================

def acessar_monitor_estoque(page, deposito="E001", monitor="SAP"):
    """Faz todo o fluxo inicial: abre o Fiori, clica no Tile e preenche a primeira tela."""
    print("[Infra] Acessando Home do SAP Fiori...")
    page.goto(URL_HOME, wait_until="commit", timeout=60000)
    time.sleep(5)
    
    try:
        page.wait_for_selector('[id="__content1"]', state="visible", timeout=15000)
        page.click('[id="__content1"]')
    except: pass
    
    time.sleep(5)
    app_frame = obter_contexto_sap(page)
    aguardar_carregamento_sap(app_frame)

    print(f"[Infra] Preenchendo Dados Iniciais (Depósito: {deposito}, Monitor: {monitor})...")
    loc_deposito = app_frame.locator('[id="M1:46:::0:34"]')
    if loc_deposito.is_visible(timeout=5000):
        limpar_e_preencher_seletor(app_frame, '[id="M1:46:::0:34"]', deposito)
        time.sleep(0.5)
        loc_deposito.click()
        page.keyboard.press("Enter") 
        aguardar_carregamento_sap(app_frame)
        
        limpar_e_preencher_seletor(app_frame, '[id="M1:46:::1:34"]', monitor)
        time.sleep(0.5)
        app_frame.locator('[id="M1:46:::1:34"]').click()
        page.keyboard.press("Enter") 
        aguardar_carregamento_sap(app_frame)
        
        try:
            btn_exec = app_frame.locator('[id="M1:50::btn[8]"]')
            if btn_exec.is_visible(timeout=2000): btn_exec.click()
            else: page.keyboard.press("F8")
        except: page.keyboard.press("F8")
        aguardar_carregamento_sap(app_frame)
        
    return app_frame

def expandir_pasta_arvore(contexto, texto_pasta, xpath_fallback=""):
    """
    Expande uma pasta na árvore do SAP pegando a linha exata (innermost tr)
    e possui um fallback para um XPath direto.
    """
    print(f"[Infra] Verificando o status da pasta: '{texto_pasta}'...")
    try:
        # Pega o texto exato primeiro
        elem_texto = contexto.get_by_text(texto_pasta, exact=True).first
        
        if elem_texto.is_visible(timeout=5000):
            elem_texto.scroll_into_view_if_needed()
            
            # MÁGICA AQUI: Sobe na árvore do HTML apenas até o PRIMEIRO <tr> que envolve esse texto.
            # Isso evita que o Playwright pegue as tabelas gigantes de layout do SAP.
            linha_da_pasta = elem_texto.locator("xpath=./ancestor::tr[1]")
            
            # Agora procuramos as setinhas DENTRO dessa linha exata
            btn_expandir = linha_da_pasta.locator('span[title*="Expandir"], span[alt*="Expandir"]')
            btn_comprimir = linha_da_pasta.locator('span[title*="Comprimir"], span[alt*="Comprimir"]')
            
            if btn_expandir.count() > 0:
                print("   -> A pasta está fechada. Clicando em 'Expandir nós'...")
                btn_expandir.first.click() # .first garante que não teremos erro de strict mode
                time.sleep(1.5)
                return True
                
            elif btn_comprimir.count() > 0:
                print("   -> A pasta já estava aberta ('Comprimir nó' detectado).")
                return True
            else:
                print("   -> Setinha não achada pelo título. Tentando pela classe...")
                linha_da_pasta.locator('.urSTExpClo, .urSTExpOp').first.click()
                time.sleep(1.5)
                return True
                
    except Exception as e:
        print(f"[Infra] O método da linha relativa falhou: {e}")

    # ===== PLANO B: XPATH DIRETO =====
    if xpath_fallback:
        print("[Infra] Fallback: Tentando clicar via XPath direto fornecido...")
        try:
            loc_xpath = contexto.locator(f"xpath={xpath_fallback}")
            if loc_xpath.is_visible(timeout=5000):
                loc_xpath.scroll_into_view_if_needed()
                loc_xpath.click()
                time.sleep(1.5)
                return True
        except Exception as e:
            print(f"[Infra] Falha no XPath direto: {e}")

    return False