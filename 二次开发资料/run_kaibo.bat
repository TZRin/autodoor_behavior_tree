@echo off
@setlocal
@chcp 65001 >nul
@cd /d "%~dp0"
@title kaibo - 开波主控面板

@echo 开波启动器
@echo 正在启动开波主控面板...
@echo.

@python --version >nul 2>&1
@if errorlevel 1 (
    @echo ERROR: Python not found. Please install Python 3.11+
    @pause
    @exit /b 1
)

@echo 正在检查依赖...
@pip install -r kaibo\requirements.txt --quiet --disable-pip-version-check
@if errorlevel 1 (
    @echo ERROR: 依赖安装失败，请检查网络或 Python/pip 环境。
    @pause
    @exit /b 1
)

@echo.
@set PYTHONPATH=%~dp0kaibo;%~dp0
@python "%~dp0kaibo\main.py" --config-dir "%~dp0config"
@set "KAIBO_EXIT_CODE=%ERRORLEVEL%"

@echo.
@if not "%KAIBO_EXIT_CODE%"=="0" (
    @echo 开波启动失败，退出码: %KAIBO_EXIT_CODE%
    @pause
)
@exit /b %KAIBO_EXIT_CODE%
