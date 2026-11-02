# Expo sunucusunu bir Expo erişim anahtarıyla (EXPO_TOKEN) başlatır. Google ile açılmış Expo hesaplarında şifre
# olmadığı için `expo login` yerine bunu kullanın. Anahtar: expo.dev → Account settings → Access tokens → Create.
# Anahtar ekranda görünmez, dosyaya yazılmaz; yalnızca bu PowerShell penceresinin ortam değişkeninde tutulur.
#   D:\HumAID\humaid_agent\mobile\run_expo_token.ps1
param([string]$HostIp = "192.168.1.113")
# (Ekrana yazılan metinler ASCII: Windows PowerShell 5.1 BOM'suz UTF-8 betikte Türkçe harfleri bozuyor.)
$secure = Read-Host "Expo erisim anahtarini yapistirin (ekranda gorunmez)" -AsSecureString
$env:EXPO_TOKEN = [System.Net.NetworkCredential]::new("", $secure).Password
if (-not $env:EXPO_TOKEN) { Write-Host "Anahtar girilmedi." -ForegroundColor Red; exit 1 }
$cli = Join-Path $PSScriptRoot "node_modules\expo\bin\cli"
Write-Host "Hesap kontrol ediliyor..."
node $cli whoami
if ($LASTEXITCODE -ne 0) { Write-Host "Anahtar gecersiz gorunuyor." -ForegroundColor Red; exit 1 }
$env:REACT_NATIVE_PACKAGER_HOSTNAME = $HostIp
node $cli start $PSScriptRoot --lan
