$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
python -m pip install PyYAML==6.0.3
if ($LASTEXITCODE) { throw 'PyYAML installation failed' }
curl.exe -fsSL https://github.com/MetaCubeX/mihomo/releases/download/v1.19.35/mihomo-windows-amd64-v1-v1.19.35.zip -o core.zip
if ($LASTEXITCODE -or (Get-FileHash core.zip).Hash -ne '41c6bb95874d4975a4438e7afbebbb148cfc3167bf81d421a7243ceb9a338962') {throw 'Core verification failed'}
Expand-Archive core.zip core -Force
$dir = "$env:LOCALAPPDATA\MiniRoute"
$legacy = "$env:LOCALAPPDATA\MiniRouteA"
if (!(Test-Path -LiteralPath $dir) -and (Test-Path -LiteralPath $legacy -PathType Container)) { $dir = $legacy }
New-Item -ItemType Directory -Force $dir | Out-Null
icacls.exe $dir /inheritance:r /grant:r "$([Security.Principal.WindowsIdentity]::GetCurrent().Name):(OI)(CI)F" "*S-1-5-18:(OI)(CI)F" | Out-Null
if ($LASTEXITCODE) { throw 'Cannot restrict data folder' }
& .\Panel.cmd
