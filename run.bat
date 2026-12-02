@echo off
rem One command: set up, rebuild everything from the workbook, run the tests, open the dashboard.
rem   run.bat                 everything
rem   run.bat --no-dashboard  stop after the tests
setlocal
cd /d "%~dp0"

rem 1. Python 3.11+
set "PY="
for %%V in (3.13 3.12 3.11) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
  )
)
if not defined PY (
  python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1 && set "PY=python"
)
if not defined PY (
  echo This needs Python 3.11 or newer, and none was found.
  echo Install it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^), then run run.bat again.
  goto :fail
)
echo.
echo 1/5  Using:
%PY% --version

rem 2. Virtual environment with pinned packages
if not exist .venv\Scripts\python.exe (
  echo.
  echo 2/5  Creating .venv and installing packages ^(first run only, a few minutes^)
  %PY% -m venv .venv || goto :fail
) else (
  echo.
  echo 2/5  Checking packages in .venv
)
set "VPY=.venv\Scripts\python.exe"
if not exist .venv\.installed (
  "%VPY%" -m pip install --quiet --upgrade pip
  "%VPY%" -m pip install --quiet -r requirements.txt || goto :fail
  type nul > .venv\.installed
)
set "PYTHONPATH=%CD%\src"

rem 3. The workbook
if not exist data\raw\*.xlsx (
  if not exist data\raw mkdir data\raw
  for %%F in ("*.xlsx" "..\*.xlsx" "..\..\*.xlsx") do if not exist data\raw\*.xlsx if exist %%F (
    copy /Y %%F data\raw\ >nul && echo Found the workbook at %%~fF and copied it into data\raw\
  )
)
if not exist data\raw\*.xlsx (
  if not exist data\raw mkdir data\raw
  echo.
  echo The task workbook is not here yet ^(it is Distag's data, so it is not shipped with the code^).
  echo Copy the Excel file you sent, e.g. Distag_KTP_Candidate_Assessment.xlsx, into:
  echo     %CD%\data\raw\
  echo Any file name ending in .xlsx works. Then run run.bat again.
  goto :fail
)
echo.
echo 3/5  Rebuilding everything from the workbook in data\raw
"%VPY%" -m distag.run_all --fresh || goto :fail

rem 4. Tests
echo.
echo 4/5  Running the tests
"%VPY%" -m pytest -q -p no:cacheprovider

if "%~1"=="--no-dashboard" (
  echo.
  echo Done. Start the dashboard any time with: run.bat
  exit /b 0
)

rem 5. Dashboard
echo.
echo 5/5  Dashboard: http://localhost:8501   ^(Ctrl+C to stop^)
echo Everything works without an API key except 'Ask Sprocket', the AI assistant page ^(see README.md^).
start "" cmd /c "timeout /t 4 >nul & start http://localhost:8501"
"%VPY%" -m streamlit run app\dashboard.py
exit /b 0

:fail
echo.
echo Setup stopped: see the message above.
pause
exit /b 1
