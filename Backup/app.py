import os
import queue
import threading
import asyncio
import pandas as pd
from fastapi import FastAPI, WebSocket
from fastapi.responses import HTMLResponse

# Importa o seu orquestrador
from main_orquestrador import orquestrar_rpas

app = FastAPI()

# ================= CONFIGURAÇÕES =================
DIR_ATENDIMENTOS = r"U:\Drives compartilhados\CD PR - CGS\Atendimentos"
DIR_SALVAR = r"U:\Drives compartilhados\CD PR - CGS\Dados\Validação de Estoque"

# ================= ROTAS DA INTERFACE =================

@app.get("/")
def ler_interface():
    with open("index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())

@app.get("/api/arquivos")
def listar_arquivos():
    if not os.path.exists(DIR_ATENDIMENTOS):
        return {"erro": "Pasta não encontrada", "arquivos": []}
    arquivos = [f for f in os.listdir(DIR_ATENDIMENTOS) if f.endswith(('.xlsx', '.xls', '.csv'))]
    return {"arquivos": arquivos}

# ================= ROTAS DE DADOS (NOVO) =================

def descobrir_colunas_exatas(df, tipo):
    """Mapeia as colunas baseando-se no layout exato do SAP e busca a quantidade"""
    col_qtd = None
    
    # 1. Busca a coluna de Quantidade dinamicamente
    for col in df.columns:
        col_lower = str(col).lower()
        if 'qtd' in col_lower or 'quant' in col_lower or 'peç' in col_lower:
            col_qtd = col
            break
            
    # 2. Regra de Ouro (Produto): Pega a coluna exata conforme o seu mapeamento
    try:
        if tipo == 'demanda':
            col_prod = df.columns[3]  # Índice 3 = Coluna D no Excel
        else:
            col_prod = df.columns[1]  # Índice 1 = Coluna B no Excel
    except IndexError:
        # Fallback caso o arquivo venha corrompido ou com menos colunas
        col_prod = df.columns[0]
        
    # Fallback para a quantidade
    if not col_qtd:
        col_qtd = df.columns[-1]
        
    return col_prod, col_qtd


@app.get("/api/validar_estoque")
def validar_estoque():
    try:
        path_demanda = os.path.join(DIR_SALVAR, "atendimento_skus.csv")
        path_estoque = os.path.join(DIR_SALVAR, "estoque_fisico.csv")

        if not os.path.exists(path_demanda) or not os.path.exists(path_estoque):
            return {"status": "erro", "mensagem": "Os arquivos de dados não foram encontrados. Rode a extração primeiro!"}

        # Lê os arquivos forçando o formato texto
        df_demanda = pd.read_csv(path_demanda, dtype=str)
        df_estoque = pd.read_csv(path_estoque, dtype=str)

        # Identifica colunas usando a nova função determinística
        prod_dem, qtd_dem = descobrir_colunas_exatas(df_demanda, 'demanda')
        prod_est, qtd_est = descobrir_colunas_exatas(df_estoque, 'estoque')

        # Trata os dados de Demanda (Ordem de Entrega)
        df_demanda['Qtd_Limpa'] = pd.to_numeric(df_demanda[qtd_dem].astype(str).str.replace('.', '').str.replace(',', '.'), errors='coerce').fillna(0)
        demanda_agrupada = df_demanda.groupby(prod_dem)['Qtd_Limpa'].sum().reset_index()
        demanda_agrupada.rename(columns={prod_dem: 'Produto', 'Qtd_Limpa': 'Qtd_Nec'}, inplace=True)

        # Trata os dados de Estoque Físico
        df_estoque['Qtd_Limpa'] = pd.to_numeric(df_estoque[qtd_est].astype(str).str.replace('.', '').str.replace(',', '.'), errors='coerce').fillna(0)
        estoque_agrupado = df_estoque.groupby(prod_est)['Qtd_Limpa'].sum().reset_index()
        estoque_agrupado.rename(columns={prod_est: 'Produto', 'Qtd_Limpa': 'Qtd_Disp'}, inplace=True)

        # Cruzamento de Dados (Left Join)
        df_final = pd.merge(demanda_agrupada, estoque_agrupado, on='Produto', how='left')
        df_final['Qtd_Disp'] = df_final['Qtd_Disp'].fillna(0)

        # Calcula o Faltante
        df_final['Faltante'] = df_final['Qtd_Nec'] - df_final['Qtd_Disp']
        
        # Filtra apenas os itens com quebra (Faltante > 0)
        df_cortes = df_final[df_final['Faltante'] > 0].copy()

        # Remove casas decimais desnecessárias para a visualização na tabela
        df_cortes['Qtd_Nec'] = df_cortes['Qtd_Nec'].astype(int)
        df_cortes['Qtd_Disp'] = df_cortes['Qtd_Disp'].astype(int)
        df_cortes['Faltante'] = df_cortes['Faltante'].astype(int)

        resultado = df_cortes.to_dict(orient='records')
        
        return {"status": "ok", "dados": resultado}

    except Exception as e:
        return {"status": "erro", "mensagem": str(e)}

# ================= WEBSOCKET DO ORQUESTRADOR =================

@app.websocket("/ws/iniciar")
async def iniciar_automacao(websocket: WebSocket):
    await websocket.accept()
    dados = await websocket.receive_json()
    arquivo_escolhido = dados.get("arquivo")
    caminho_completo = os.path.join(DIR_ATENDIMENTOS, arquivo_escolhido)
    
    fila_logs = queue.Queue()
    def enviar_log_web(mensagem):
        fila_logs.put(mensagem)
        
    thread_rpa = threading.Thread(target=orquestrar_rpas, args=(caminho_completo, enviar_log_web))
    thread_rpa.start()
    
    while thread_rpa.is_alive() or not fila_logs.empty():
        while not fila_logs.empty():
            msg = fila_logs.get()
            await websocket.send_text(msg)
        await asyncio.sleep(0.2)
        
    await websocket.send_text("✅ [SISTEMA] Processo Orquestrado Finalizado!")