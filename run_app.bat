@echo off
REM Starts the Streamlit app in your browser (http://localhost:8501).
cd /d "%~dp0"
call .venv\Scripts\activate.bat
streamlit run app.py
