@echo off
chcp 65001 >nul
set JAVA_HOME=%~dp0.tools\jdk8u514-b01
set PATH=%JAVA_HOME%\bin;%PATH%
echo [1/2] 正在启动 Python ReAct AI Agent 服务 (http://127.0.0.1:8001) ...
start "StarMall-AI-Agent" /min C:\Users\eason\anaconda3\python.exe "%~dp0ai-agent\app.py"
echo [2/2] 正在启动星选优品 StarMall Java 后端 (http://localhost:28089) ...
echo 启动完成后请打开浏览器访问: http://localhost:28089
echo 后台管理地址: http://localhost:28089/admin (账号: admin 密码: 123456)
echo.
"%JAVA_HOME%\bin\java.exe" -jar "%~dp0newbee-mall-master\target\newbee-mall-1.0.0-SNAPSHOT.jar"
pause
