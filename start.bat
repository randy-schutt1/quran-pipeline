@echo off
cd /d "%~dp0"
set PORT=3007
if not exist venv (
  echo Setting up Python environment...
  python -m venv venv
  call venv\Scripts\pip install -q -r requirements.txt
)
echo Quran Pipeline -^> http://localhost:%PORT%
call venv\Scripts\uvicorn server:app --host 127.0.0.1 --port %PORT% --reload
