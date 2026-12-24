@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating Python environment...
  python -m venv .venv
  .venv\Scripts\python.exe -m pip install --quiet --upgrade pip
  .venv\Scripts\python.exe -m pip install --quiet -r requirements.txt
)
if exist "song.mp3" (
  .venv\Scripts\python.exe play.py --audio song.mp3 %*
) else (
  .venv\Scripts\python.exe play.py %*
)
