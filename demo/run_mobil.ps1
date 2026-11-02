# AfetSinyal Koordinasyon Merkezi — ağdan (telefon / tablet / başka bilgisayar) erişim için. PowerShell'de:
#   D:\HumAID\humaid_agent\demo\run_mobil.ps1
# UYARI: site bu ağdaki herkese açılır (yalnızca görevli girişi görünür). Yalnızca güvendiğiniz ağda çalıştırın;
# Windows güvenlik duvarı sorarsa yalnızca "Özel ağlar" için izin verin. Kapatmak için Ctrl+C.
. (Join-Path (Split-Path -Parent $PSScriptRoot) "scripts\env_local.ps1")
$ips = Get-NetIPAddress -AddressFamily IPv4 -PrefixOrigin Dhcp,Manual -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
    Select-Object -ExpandProperty IPAddress
Write-Host ""
Write-Host "Koordinasyon merkezi (ayni Wi-Fi, gorevli girisi):" -ForegroundColor Green
foreach ($ip in $ips) { Write-Host "  http://${ip}:8501" -ForegroundColor Green }
Write-Host ""
streamlit run (Join-Path $PSScriptRoot "app.py") --server.address 0.0.0.0 --server.port 8501 --browser.gatherUsageStats false
