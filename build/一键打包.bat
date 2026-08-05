@echo off
chcp 65001 >nul
REM ============================================================
REM  一键打包脚本 - 双击运行
REM  作用：安装依赖、转换图标、打包 exe，结果输出到 build\dist
REM ============================================================

cd /d "%~dp0"
REM 优先使用项目虚拟环境，确保打包解释器和项目依赖一致。
if exist "%~dp0..\.even\Scripts\python.exe" (
    "%~dp0..\.even\Scripts\python.exe" build.py
) else (
    python build.py
)

echo.
echo ============================================
echo  打包结束，请查看上方输出。
echo  可执行文件位于：build\dist\ProxyTool.exe
echo ============================================
pause
