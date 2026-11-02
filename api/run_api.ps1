# Afet Yardım API — yerel çalıştırma. PowerShell'de:
#   D:\HumAID\humaid_agent\api\run_api.ps1            → yalnızca bu bilgisayar (http://127.0.0.1:8765/docs)
#   D:\HumAID\humaid_agent\api\run_api.ps1 -Ag        → aynı Wi-Fi'deki telefonlar da erişir (giriş/şifre yalnızca
#                                                       yönetici uçlarında; güvendiğiniz ağda kullanın)
# Türkçe model açılışta arka planda ~20-30 sn'de yüklenir; o sürede /api/v1/saglik "model_yukleniyor" der.
param([switch]$Ag)
. (Join-Path (Split-Path -Parent $PSScriptRoot) "scripts\env_local.ps1")
$addr = if ($Ag) { "0.0.0.0" } else { "127.0.0.1" }
if ($Ag) {
    Get-NetIPAddress -AddressFamily IPv4 -PrefixOrigin Dhcp,Manual -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
        ForEach-Object { Write-Host "  http://$($_.IPAddress):8765/docs" -ForegroundColor Green }
}
Set-Location (Split-Path -Parent $PSScriptRoot)
python -m uvicorn api.main:app --host $addr --port 8765
