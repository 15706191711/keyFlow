# KeyFlow Windows 目录版打包（输出 dist\KeyFlow\KeyFlow.exe）
# 依赖：pip install pyinstaller（及 requirements.txt）
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
python -m pip install pyinstaller -q
python -m PyInstaller KeyFlow.spec --noconfirm --clean
Write-Host "完成：dist\KeyFlow\KeyFlow.exe（同目录会出现 data 文件夹存配置与宏）"
