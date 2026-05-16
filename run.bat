@echo off
REM 病理TAT监控系统 - 快速启动脚本
REM 用法: run.bat [command]
REM commands: all (default), data, cli, web

setlocal

REM 设置项目根目录
set PROJECT_ROOT=%~dp0
cd /d "%PROJECT_ROOT%"

echo ============================================
echo 病理TAT监控与追踪系统 - 快速启动
echo ============================================
echo.

REM 解析命令参数
set COMMAND=%1
if "%COMMAND%"=="" set COMMAND=all

REM 生成模拟数据
if "%COMMAND%"=="all" goto data
if "%COMMAND%"=="data" goto data
goto cli_start

:data
echo [1/3] 生成模拟数据...
python -m src.data.specimen_generator
if errorlevel 1 (
    echo 错误: 数据生成失败
    exit /b 1
)
echo.

:cli_start
REM 启动CLI报告
if "%COMMAND%"=="all" goto web
if "%COMMAND%"=="cli" (
    echo [2/3] 运行CLI报告示例...
    python -m src.cli report --hospital 晨星医院
    echo.
    echo 要查看更多CLI命令:
    echo   python -m src.cli report --help
    echo   python -m src.cli alert --help
    echo   python -m src.cli query --help
    goto end
)

:web
REM 启动Web服务
if "%COMMAND%"=="web" goto start_web
echo [3/3] 启动Web服务...
echo.

cd web
echo 检查npm依赖...
if not exist node_modules (
    echo 安装npm依赖...
    call npm install
)

echo 启动Web服务...
start http://localhost:3000/dashboard.html
call npm start

:end
echo.
echo ============================================
echo 启动完成！
echo.
echo 常用命令:
echo   run.bat data    - 重新生成模拟数据
echo   run.bat cli    - 仅运行CLI示例
echo   run.bat web    - 仅启动Web服务
echo   run.bat all    - 执行全部步骤（默认）
echo ============================================