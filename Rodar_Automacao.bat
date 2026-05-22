@echo off
chcp 65001 > nul
title Automação de Indicadores de Time - DB1

echo ========================================================
echo   Verificando Ambiente de Execução da Automação
echo ========================================================
echo.

:: Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo [AVISO] Python não foi encontrado no seu sistema.
    echo Tentando instalar o Python 3.11 automaticamente via Winget...
    echo.
    winget install --id Python.Python.3.11 --exact --silent --accept-source-agreements --accept-package-agreements
    if errorlevel 1 (
        echo [ERRO] Não foi possível instalar o Python automaticamente.
        echo Por favor, instale o Python manualmente na Microsoft Store ou em python.org
        pause
        exit /b 1
    )
    echo [SUCESSO] Python 3.11 foi instalado com sucesso!
    echo.
    echo ========================================================
    echo   ATENÇÃO: Por favor, REINICIE a sua janela do terminal ou 
    echo   abra o arquivo "Rodar_Automacao.bat" novamente para carregar
    echo   o Python recém-instalado nas variáveis do sistema.
    echo ========================================================
    pause
    exit /b 0
)

:: Check if virtual environment exists, if not create it
if not exist venv (
    echo [1/3] Criando ambiente virtual Python (venv)...
    python -m venv venv
    if errorlevel 1 (
        echo [ERRO] Erro ao criar o ambiente virtual venv.
        pause
        exit /b 1
    )
)

:: Activate virtual env and install requirements
echo [2/3] Ativando ambiente virtual e instalando dependências...
call venv\Scripts\activate
python -m pip install --upgrade pip >nul 2>&1
pip install -r requirements.txt
if errorlevel 1 (
    echo [ERRO] Erro ao instalar os pacotes do requirements.txt.
    pause
    exit /b 1
)

:: Install playwright drivers
echo [3/3] Verificando drivers do Playwright...
playwright install chromium
if errorlevel 1 (
    echo [ERRO] Erro ao instalar os drivers do Playwright.
    pause
    exit /b 1
)

:: Run automation
echo.
echo ========================================================
echo   Iniciando a Automação de Indicadores...
echo ========================================================
echo.
python main.py

echo.
echo ========================================================
echo   Execução Finalizada!
echo ========================================================
pause
