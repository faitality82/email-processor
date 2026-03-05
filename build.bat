@echo off
REM =============================================================================
REM Email Attachment Processor — Build Script
REM Creates a single .exe using PyInstaller
REM =============================================================================
REM
REM Prerequisites:
REM   pip install -r requirements.txt
REM
REM Output:
REM   dist\EmailProcessor.exe
REM =============================================================================

echo Building EmailProcessor.exe ...

REM Find customtkinter package location
for /f "delims=" %%i in ('python -c "import customtkinter; import os; print(os.path.dirname(customtkinter.__file__))"') do set CTK_PATH=%%i

if "%CTK_PATH%"=="" (
    echo ERROR: customtkinter not found. Run: pip install customtkinter
    exit /b 1
)

echo Found customtkinter at: %CTK_PATH%

pyinstaller --onefile --noconsole --name EmailProcessor ^
    --add-data "%CTK_PATH%;customtkinter" ^
    --hidden-import pystray._win32 ^
    --hidden-import PIL._tkinter_finder ^
    --collect-all customtkinter ^
    gui.py

if %errorlevel% neq 0 (
    echo.
    echo BUILD FAILED. Check errors above.
    exit /b 1
)

echo.
echo ============================================
echo  BUILD COMPLETE
echo  Output: dist\EmailProcessor.exe
echo ============================================
pause
