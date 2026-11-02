# Afet Yardım mobil uygulamasını telefonda (Expo Go) açmak için. PowerShell'de:
#   D:\HumAID\humaid_agent\mobile\run_telefon.ps1
# 1) API'yi aynı Wi-Fi'ye açık olarak ayrı bir pencerede başlatır (port 8765).
# 2) Expo geliştirme sunucusunu başlatır ve bir QR kod gösterir; telefonda Expo Go ile okutun.
# UYARI: API bu ağdaki herkese açılır (yönetici uçları şifreli). Yalnızca güvendiğiniz ağda çalıştırın;
# Windows güvenlik duvarı sorarsa yalnızca "Özel ağlar" için izin verin. Kapatmak için iki pencerede de Ctrl+C.
$api = Join-Path (Split-Path -Parent $PSScriptRoot) "api\run_api.ps1"
Start-Process powershell -ArgumentList "-NoExit", "-File", "`"$api`"", "-Ag"
Set-Location $PSScriptRoot
npx expo start --lan
