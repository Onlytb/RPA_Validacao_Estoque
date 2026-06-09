import threading

# Lock global para evitar que threads concorrentes acessem/modifiquem a Área de Transferência simultaneamente
clipboard_lock = threading.Lock()

# Evento para sinalizar que a extração do arquivo base de atendimento (Ordem de Entrega) terminou
evento_atendimento_pronto = threading.Event()

# Dicionário de status compartilhado sobre a execução do robô Ordem de Entrega
status_ordem_entrega = {
    "concluido": False,
    "sucesso": False,
    "erro": ""
}
