@echo off
echo ==========================================
echo Iniciando o Ambiente Virtual e o Servidor...
echo ==========================================

:: 1. Ativa o ambiente virtual usando o ativador próprio para CMD
call .\venv\Scripts\activate.bat

:: 2. Inicia o servidor na porta 8099 (Altere "app:app" se o seu arquivo principal tiver outro nome)
uvicorn app:app --host 0.0.0.0 --port 8099 --reload

:: 3. Pausa a tela caso o servidor feche ou dê erro, para você conseguir ler a mensagem
pause