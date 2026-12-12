@echo off
rem One-time setup. Needs Python 3.11 or newer from python.org ("Add Python to PATH" ticked).
cd /d "%~dp0"
python -m venv .venv || goto :fail
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || goto :fail
if not exist .env (
  copy .env.example .env >nul
  python -c "import secrets,pathlib; p=pathlib.Path('.env'); p.write_text(p.read_text().replace('replace-with-a-long-random-string', secrets.token_urlsafe(50)))"
)
python manage.py migrate || goto :fail
python manage.py setup_gym || goto :fail
python manage.py collectstatic --noinput || goto :fail
echo.
echo Now create the owner login (Login ID + Password):
python admin_create.py
echo Setup finished. Run start_windows.bat
pause
exit /b 0
:fail
echo Setup failed. Read the message above.
pause
exit /b 1
