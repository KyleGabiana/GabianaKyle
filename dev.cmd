@echo off
setlocal
cd /d "%~dp0"

if not defined DJANGO_SECRET_KEY (
    for /f "delims=" %%K in ('project\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"') do set "DJANGO_SECRET_KEY=%%K"
)
if not defined DJANGO_SECRET_KEY (
    echo Failed to create a temporary development secret key.
    exit /b 1
)
if not defined DJANGO_DEBUG set "DJANGO_DEBUG=true"
if not defined DJANGO_ALLOWED_HOSTS set "DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1"

if "%~1"=="" (
    project\Scripts\python.exe manage.py runserver
) else (
    project\Scripts\python.exe manage.py %*
)
exit /b %ERRORLEVEL%
