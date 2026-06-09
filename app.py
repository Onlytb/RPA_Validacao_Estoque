import os
import glob
import queue
import threading
import asyncio
import pandas as pd
from datetime import datetime
from fastapi import FastAPI, WebSocket
from fastapi.responses import HTMLResponse

# Importa o seu orquestrador
from main_orquestrador import orquestrar_rpas

# Sistema de Logs em arquivo
import sistema_logs

app = FastAPI()

# ================= CONFIGURAÇÕES =================
DIR_ATENDIMENTOS = r"U:\Drives compartilhados\CD PR - CGS\Atendimentos"
DIR_SALVAR = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque"
DIR_HISTORICO = os.path.join(DIR_SALVAR, "Histórico Validação de Estoque")

if not os.path.exists(DIR_HISTORICO):
    os.makedirs(DIR_HISTORICO)

robo_em_uso = False

# ================= ROTAS DA INTERFACE =================

@app.get("/")
def ler_interface():
    with open("index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())

@app.get("/api/arquivos")
def listar_arquivos():
    if not os.path.exists(DIR_ATENDIMENTOS):
        return {"erro": "Pasta não encontrada", "arquivos": []}
    
    arquivos_validos = [f for f in os.listdir(DIR_ATENDIMENTOS) if f.endswith(('.xlsx', '.xls', '.csv'))]
    arquivos_com_data = []
    
    for arquivo in arquivos_validos:
        caminho_completo = os.path.join(DIR_ATENDIMENTOS, arquivo)
        tempo_modificacao = os.path.getmtime(caminho_completo)
        arquivos_com_data.append((arquivo, tempo_modificacao))
        
    arquivos_com_data.sort(key=lambda x: x[1], reverse=True)
    arquivos_ordenados = [item[0] for item in arquivos_com_data]
    
    return {"arquivos": arquivos_ordenados}

@app.get("/api/status")
def checar_status():
    global robo_em_uso
    return {"ocupado": robo_em_uso}

# ================= ROTAS DE DADOS =================

def descobrir_colunas_exatas(df, tipo):
    col_qtd = None
    for col in df.columns:
        col_lower = str(col).lower()
        if 'qtd' in col_lower or 'quant' in col_lower or 'peç' in col_lower:
            col_qtd = col
            break
            
    try:
        if tipo == 'demanda': col_prod = df.columns[3]
        else: col_prod = df.columns[1]
    except IndexError:
        col_prod = df.columns[0]
        
    if not col_qtd: col_qtd = df.columns[-1]
    return col_prod, col_qtd

@app.get("/api/validar_estoque")
def validar_estoque(arquivo_base: str = "Último processamento"):
    try:
        dados_cortes = []
        caminho_atendimento = os.path.join(DIR_SALVAR, "atendimento_skus.csv")
        caminho_estoque = os.path.join(DIR_SALVAR, "estoque_fisico.csv")

        if os.path.exists(caminho_atendimento) and os.path.exists(caminho_estoque):
            df_atend = pd.read_csv(caminho_atendimento, dtype=str)
            df_estoque = pd.read_csv(caminho_estoque, dtype=str)

            col_prod_atend, col_qtd_atend = descobrir_colunas_exatas(df_atend, 'demanda')
            col_prod_estoque, col_qtd_estoque = descobrir_colunas_exatas(df_estoque, 'estoque')

            df_atend[col_prod_atend] = df_atend[col_prod_atend].astype(str).str.strip()
            df_atend[col_qtd_atend] = pd.to_numeric(df_atend[col_qtd_atend].astype(str).str.replace(',', '.'), errors='coerce').fillna(0)
            
            demanda = df_atend.groupby(col_prod_atend)[col_qtd_atend].sum().reset_index()
            demanda.columns = ['Produto', 'Qtd_Nec']

            df_estoque[col_prod_estoque] = df_estoque[col_prod_estoque].astype(str).str.strip().str.replace(r'\.0$', '', regex=True)
            df_estoque[col_qtd_estoque] = pd.to_numeric(df_estoque[col_qtd_estoque].astype(str).str.replace(',', '.'), errors='coerce').fillna(0)
            
            estoque = df_estoque.groupby(col_prod_estoque)[col_qtd_estoque].sum().reset_index()
            estoque.columns = ['Produto', 'Qtd_Disp']

            df_cruzamento = pd.merge(demanda, estoque, on='Produto', how='left')
            df_cruzamento['Qtd_Disp'] = df_cruzamento['Qtd_Disp'].fillna(0)
            df_cruzamento['Faltante'] = df_cruzamento['Qtd_Nec'] - df_cruzamento['Qtd_Disp']
            df_cortes = df_cruzamento[df_cruzamento['Faltante'] > 0].copy()

            for _, row in df_cortes.iterrows():
                dados_cortes.append({
                    'Produto': str(row['Produto']),
                    'Qtd_Nec': int(row['Qtd_Nec']),
                    'Qtd_Disp': int(row['Qtd_Disp']),
                    'Faltante': int(row['Faltante'])
                })
        
        caminho_0100 = os.path.join(DIR_SALVAR, "pickmap_0100.csv")
        caminho_0200 = os.path.join(DIR_SALVAR, "pickmap_0200.csv")
        caminho_packspec = os.path.join(DIR_SALVAR, "packspeck.csv")
        
        cadastrar_linha = []
        cadastrar_200 = []
        cadastrar_packspec = []
        sem_ref_pallet = []
        caminho_qt_pallet = os.path.join(DIR_SALVAR, "qt_por_pallet_material.csv")
        
        if os.path.exists(caminho_atendimento):
            df_atend = pd.read_csv(caminho_atendimento, dtype=str)
            if len(df_atend.columns) > 3:
                # Descobre as colunas de produto e quantidade
                col_prod_atend, col_qtd_atend = descobrir_colunas_exatas(df_atend, 'demanda')
                
                # Calcula a quantidade total por SKU
                df_atend_calc = df_atend.copy()
                df_atend_calc[col_prod_atend] = df_atend_calc[col_prod_atend].astype(str).str.strip()
                df_atend_calc[col_qtd_atend] = pd.to_numeric(df_atend_calc[col_qtd_atend].astype(str).str.replace(',', '.'), errors='coerce').fillna(0)
                
                demanda_total = df_atend_calc.groupby(col_prod_atend)[col_qtd_atend].sum().reset_index()
                demanda_total.columns = ['Produto', 'Qtd_Total']
                
                # Ignora produtos com quantidade total menor ou igual a zero
                df_validos = demanda_total[demanda_total['Qtd_Total'] > 0]
                skus_atendimento = set(df_validos['Produto'].dropna().str.strip().tolist())
                
                # Validação Pickmap 0100
                if os.path.exists(caminho_0100):
                    df_0100 = pd.read_csv(caminho_0100, dtype=str)
                    if len(df_0100.columns) > 1:
                        skus_0100 = set(df_0100.iloc[:, 1].dropna().str.strip().tolist())
                        cadastrar_linha = sorted(list(skus_atendimento - skus_0100))
                
                # Validação Pickmap 0200 — Nova lógica com critério de qt_por_pallet
                if os.path.exists(caminho_0200):
                    df_0200 = pd.read_csv(caminho_0200, dtype=str)
                    if len(df_0200.columns) > 1:
                        skus_0200 = set(df_0200.iloc[:, 1].dropna().str.strip().tolist())
                        
                        # Carrega referência de qt_por_pallet
                        if os.path.exists(caminho_qt_pallet):
                            df_pallet = pd.read_csv(caminho_qt_pallet, dtype=str)
                            df_pallet['material'] = df_pallet['material'].astype(str).str.strip()
                            df_pallet['qt_por_pallet'] = pd.to_numeric(df_pallet['qt_por_pallet'].astype(str).str.replace(',', '.'), errors='coerce').fillna(0)
                            pallet_ref = dict(zip(df_pallet['material'], df_pallet['qt_por_pallet']))
                        else:
                            pallet_ref = {}
                        
                        for _, row in df_validos.iterrows():
                            prod = str(row['Produto'])
                            qt_total = row['Qtd_Total']
                            
                            if prod in skus_0200:
                                continue  # Já cadastrado no 200
                            
                            if prod in pallet_ref:
                                if qt_total >= pallet_ref[prod]:
                                    cadastrar_200.append(prod)
                            else:
                                # Produto sem referência no qt_por_pallet_material.csv
                                sem_ref_pallet.append(prod)
                        
                        cadastrar_200 = sorted(cadastrar_200)
                        sem_ref_pallet = sorted(sem_ref_pallet)
                        
                # Validação PackSpec (NOVO) - Analisa a Coluna B (índice 1) do packspeck.csv
                if os.path.exists(caminho_packspec):
                    df_pack = pd.read_csv(caminho_packspec, dtype=str)
                    if len(df_pack.columns) > 1:
                        skus_pack = set(df_pack.iloc[:, 1].dropna().str.strip().tolist())
                        cadastrar_packspec = sorted(list(skus_atendimento - skus_pack))

        return {
            "status": "sucesso",
            "arquivo_origem": arquivo_base,
            "dados": dados_cortes,
            "cadastrar_linha": cadastrar_linha,
            "cadastrar_200": cadastrar_200,
            "cadastrar_packspec": cadastrar_packspec,
            "sem_ref_pallet": sem_ref_pallet
        }

    except Exception as e:
        return {"status": "erro", "mensagem": str(e)}

@app.get("/api/ultima_analise")
def obter_ultima_analise():
    caminho_atendimento = os.path.join(DIR_SALVAR, "atendimento_skus.csv")
    if not os.path.exists(caminho_atendimento):
        return {"status": "vazio"}
        
    resultado = validar_estoque("Análise Salva Anteriormente")
    
    if resultado["status"] == "sucesso":
        return resultado
    else:
        return {"status": "vazio"}

# ================= WEBSOCKET DO ORQUESTRADOR =================

@app.websocket("/ws/iniciar")
async def iniciar_automacao(websocket: WebSocket):
    global robo_em_uso
    await websocket.accept()
    
    if robo_em_uso:
        await websocket.send_text("❌ [SISTEMA] O robô já está em uso por outro usuário no momento! Aguarde.")
        await websocket.close()
        return

    robo_em_uso = True
    
    try:
        dados = await websocket.receive_json()
        arquivo_escolhido = dados.get("arquivo")
        caminho_completo = os.path.join(DIR_ATENDIMENTOS, arquivo_escolhido)
        
        inicio_execucao = datetime.now()
        fila_logs = queue.Queue()
        ultimo_erro = [""]  # lista mutável para capturar dentro da closure

        def enviar_log_web(mensagem):
            # Grava em arquivo além de enfileirar para o WebSocket
            nivel = "ERROR" if "❌" in mensagem else "INFO"
            sistema_logs.registrar_log_detalhado(mensagem, nivel=nivel)
            if nivel == "ERROR":
                ultimo_erro[0] = mensagem
            fila_logs.put(mensagem)

        thread_rpa = threading.Thread(target=orquestrar_rpas, args=(caminho_completo, enviar_log_web))
        thread_rpa.start()

        teve_erro = False

        while thread_rpa.is_alive() or not fila_logs.empty():
            while not fila_logs.empty():
                msg = fila_logs.get()
                if "❌" in msg:
                    teve_erro = True
                await websocket.send_text(msg)
            await asyncio.sleep(0.2)

        fim_execucao = datetime.now()
        status_final = "FALHA" if teve_erro else "SUCESSO"
        sistema_logs.registrar_resumo_execucao(
            arquivo_base=arquivo_escolhido,
            inicio=inicio_execucao,
            fim=fim_execucao,
            status=status_final,
            detalhes_erro=ultimo_erro[0] if teve_erro else ""
        )

        if not teve_erro:
            await websocket.send_text("✅ [SISTEMA] Processo Orquestrado Finalizado!")
        else:
            await websocket.send_text("❌ [SISTEMA] Processo abortado com falha.")

    finally:
        robo_em_uso = False