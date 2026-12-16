@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\streamlit.exe" (
    echo Starting SEISMOVISION dashboard from local virtual environment...
    ".venv\Scripts\streamlit.exe" run app.py
    goto :eof
)

where streamlit >nul 2>nul
if %errorlevel%==0 (
    echo Starting SEISMOVISION dashboard...
    streamlit run app.py
    goto :eof
)

echo [ERROR] Streamlit was not found.
echo Please create a virtual environment and install dependencies first:
echo     python -m venv .venv
echo     .venv\Scripts\activate
echo     pip install -r requirements.txt
pause
