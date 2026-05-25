# Prescription Triage Console - 演示启动脚本 (Windows PowerShell)
# 使用方法: .\run_demo.ps1

Write-Host "=== 处方分诊控制台 - 演示脚本 ===" -ForegroundColor Cyan
Write-Host ""

$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

Write-Host "[1/4] 检查依赖..." -ForegroundColor Yellow

# 检查 Python
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    Write-Host "  Python 未找到，请先安装 Python 3.10+" -ForegroundColor Red
    exit 1
}
Write-Host "  ✓ Python 已安装" -ForegroundColor Green

# 检查 Node.js
$nodeCmd = Get-Command node -ErrorAction SilentlyContinue
if (-not $nodeCmd) {
    Write-Host "  Node.js 未找到，请先安装 Node.js 18+" -ForegroundColor Red
    exit 1
}
Write-Host "  ✓ Node.js 已安装" -ForegroundColor Green

# 检查 npm
$npmCmd = Get-Command npm -ErrorAction SilentlyContinue
if (-not $npmCmd) {
    Write-Host "  npm 未找到" -ForegroundColor Red
    exit 1
}
Write-Host "  ✓ npm 已安装" -ForegroundColor Green

Write-Host ""
Write-Host "[2/4] 安装 Python 依赖..." -ForegroundColor Yellow
Set-Location "$ProjectDir\src\python"
if (Test-Path "requirements.txt") {
    pip install -r requirements.txt -q
    Write-Host "  ✓ Python 依赖已安装" -ForegroundColor Green
}

Write-Host ""
Write-Host "[3/4] 安装 Node.js 依赖..." -ForegroundColor Yellow
Set-Location "$ProjectDir\src\node"
if (Test-Path "package.json") {
    npm install --silent
    Write-Host "  ✓ Node.js 依赖已安装" -ForegroundColor Green
}

Set-Location $ProjectDir

Write-Host ""
Write-Host "[4/4] 启动服务..." -ForegroundColor Yellow

# 启动 Python Bridge (后台)
Write-Host "  启动 Python Bridge (端口 5000)..." -ForegroundColor Cyan
Start-Process -FilePath "python" -ArgumentList "-m bridge --rules data/drug_safety_rules.json" -WindowStyle Hidden -PassThru
Start-Sleep -Seconds 2

# 启动 Node.js API (后台)
Write-Host "  启动 Node.js API (端口 3000)..." -ForegroundColor Cyan
$nodeProcess = Start-Process -FilePath "npm" -ArgumentList "start" -WorkingDirectory "$ProjectDir\src\node" -WindowStyle Hidden -PassThru
Start-Sleep -Seconds 3

Write-Host ""
Write-Host "=== 服务已启动 ===" -ForegroundColor Green
Write-Host ""
Write-Host "API 地址: http://localhost:3000" -ForegroundColor White
Write-Host "Bridge: http://localhost:5000" -ForegroundColor White
Write-Host "WebSocket: ws://localhost:3000/ws" -ForegroundColor White
Write-Host ""
Write-Host "=== 演示命令 ===" -ForegroundColor Yellow
Write-Host ""
Write-Host "1. 健康检查:" -ForegroundColor White
Write-Host '   curl http://localhost:3000/health' -ForegroundColor Gray
Write-Host ""
Write-Host "2. 提交测试处方 (华法林+阿司匹林 禁忌联用):" -ForegroundColor White
Write-Host '   Invoke-RestMethod -Method Post -Uri "http://localhost:3000/api/prescriptions/submit" -ContentType "application/json" -Body (@{prescription_id="TEST001";patient_id="P001";drug_list=@(@{drug_code="WARFARIN";drug_name="华法林";dose=5;unit="mg";route="oral"},@{drug_code="ASPIRIN";drug_name="阿司匹林";dose=100;unit="mg";route="oral"});renal_function=@{eGFR=90}} | ConvertTo-Json)' -ForegroundColor Gray
Write-Host ""
Write-Host "3. 查看优先队列:" -ForegroundColor White
Write-Host '   curl http://localhost:3000/api/triage-queue' -ForegroundColor Gray
Write-Host ""
Write-Host "4. 查看队列统计:" -ForegroundColor White
Write-Host '   curl http://localhost:3000/api/triage-queue/stats' -ForegroundColor Gray
Write-Host ""
Write-Host "按 Ctrl+C 停止所有服务，或关闭此窗口" -ForegroundColor Yellow

# 等待中断
try {
    while ($true) {
        Start-Sleep -Seconds 1
    }
} finally {
    Write-Host ""
    Write-Host "正在停止服务..." -ForegroundColor Yellow
    Stop-Process -Name "python" -ErrorAction SilentlyContinue
    Stop-Process -Name "node" -ErrorAction SilentlyContinue
    Write-Host "服务已停止" -ForegroundColor Green
}