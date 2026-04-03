# Install KeyFlow Python deps without broken proxy env (fixes ProxyError on Windows).
# Run: powershell -ExecutionPolicy Bypass -File scripts\install_deps.ps1

$ErrorActionPreference = "Stop"

$env:HTTP_PROXY = ""
$env:HTTPS_PROXY = ""
$env:http_proxy = ""
$env:https_proxy = ""
$env:ALL_PROXY = ""
$env:all_proxy = ""

$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

python -m pip install -r requirements.txt `
  -i https://pypi.org/simple `
  --trusted-host pypi.org `
  --trusted-host files.pythonhosted.org

Write-Host "Done."
