@echo off
REM filepath: c:\Users\eric.lu\Desktop\DL\模型窗口\start_app.bat
REM 設置控制台代碼頁為 UTF-8
chcp 65001 >nul

REM 設置 Python 編碼環境變數
set PYTHONIOENCODING=utf-8
set PYTHONLEGACYWINDOWSSTDIO=utf-8

REM 設置 Qt 相關環境變數
set QT_AUTO_SCREEN_SCALE_FACTOR=1
set QT_SCALE_FACTOR=1

REM 設置終端支持 emoji（可選）
set PYTHONUTF8=1

REM 啟動 Python 程序
echo 正在啟動聊天程序...
echo 正在檢測 Qt 環境...
echo.
"%~dp0.venv\Scripts\python.exe" "%~dp0run_openrouter.py"

REM 程序結束後暫停，方便查看錯誤訊息
echo.
echo 程序已結束，按任意鍵退出...
pause >nul