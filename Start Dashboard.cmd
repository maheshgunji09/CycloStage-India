@echo off
cd /d "%~dp0"
python -m streamlit run streamlit_app.py
if errorlevel 1 pause
