# AfetSinyal'i internetten erisilebilir yapar (ucretsiz Cloudflare "quick tunnel"; hesap gerekmez):
#   - Uygulama (web surumu) + API  -> https://....trycloudflare.com   (vatandas: telefonda linke tiklar)
#   - Koordinasyon merkezi          -> https://....trycloudflare.com   (gorevli girisi)
# Bilgisayar acik ve bu pencereler calisir durumda oldugu surece calisir; adresler her baslatista degisir.
# Kullanim (PowerShell):
#   D:\HumAID\humaid_agent\scripts\run_internet.ps1            # baslat
#   D:\HumAID\humaid_agent\scripts\run_internet.ps1 -Derle     # once uygulamanin web surumunu yeniden derle
# Gerekli: D:\HumAID\tools\cloudflared.exe (https://github.com/cloudflare/cloudflared/releases ->
#          cloudflared-windows-amd64.exe, adini cloudflared.exe yapin).
# UYARI: panel ve API internete acilir. Guclu sifreler kullanin; baskalarina "gorevli" (super degil) hesap verin.
# Kapatmak icin acilan pencereleri kapatin.
param([switch]$Derle)

$Root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)          # D:\HumAID
$Repo = Split-Path -Parent $PSScriptRoot                               # D:\HumAID\humaid_agent
$Cf = Join-Path $Root "tools\cloudflared.exe"
$Web = Join-Path $Root "web"
$Logs = Join-Path $Root "tools\tunel_kayitlari"

if (-not (Test-Path $Cf)) {
    Write-Host "cloudflared bulunamadi: $Cf" -ForegroundColor Red
    Write-Host "Indirin: https://github.com/cloudflare/cloudflared/releases (cloudflared-windows-amd64.exe)"
    Write-Host "ve '$Cf' olarak kaydedin."
    exit 1
}
if ($Derle -or -not (Test-Path (Join-Path $Web "index.html"))) {
    Write-Host "Uygulamanin web surumu derleniyor..." -ForegroundColor Cyan
    Push-Location (Join-Path $Repo "mobile")
    $env:CI = "1"
    npx expo export -p web --output-dir $Web
    Pop-Location
}
New-Item -ItemType Directory -Force $Logs | Out-Null

# API + web surumu (ayni adres) ve koordinasyon merkezi: ayri pencerelerde. Zaten calisiyorsa yeniden acilmaz
# (calisan API web surumunu sunmuyorsa kapatip bu betigi yeniden calistirin).
function Listening($port) { [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) }
if (Listening 8765) {
    Write-Host "API zaten calisiyor (8765)." -ForegroundColor Yellow
} else {
    $api = "`$env:HUMAID_WEB_DIR='$Web'; & '$Repo\api\run_api.ps1'"
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $api
}
if (Listening 8501) {
    Write-Host "Koordinasyon merkezi zaten calisiyor (8501)." -ForegroundColor Yellow
} else {
    Start-Process powershell -ArgumentList "-NoExit", "-File", "`"$Repo\demo\run_mobil.ps1`""
}

# Tuneller: cloudflared adresi kendi kaydina yazar; oradan okunur
$tunnels = @{ "Uygulama (vatandas)" = 8765; "Koordinasyon merkezi" = 8501 }
$urls = @{}
foreach ($name in $tunnels.Keys) {
    $port = $tunnels[$name]
    $log = Join-Path $Logs "tunel_$port.log"
    if (Test-Path $log) { Clear-Content $log }
    Start-Process $Cf -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://localhost:$port", "--logfile", "`"$log`"" `
        -WindowStyle Minimized
    $urls[$name] = $log
}
Write-Host "Tuneller aciliyor (en fazla ~30 sn)..." -ForegroundColor Cyan
$found = @{}
for ($i = 0; $i -lt 30 -and $found.Count -lt $urls.Count; $i++) {
    Start-Sleep -Seconds 1
    foreach ($name in $urls.Keys) {
        if ($found.ContainsKey($name)) { continue }
        $m = Select-String -Path $urls[$name] -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($m) { $found[$name] = $m.Matches[0].Value }
    }
}
Write-Host ""
foreach ($name in $found.Keys) { Write-Host ("  {0,-22} {1}" -f $name, $found[$name]) -ForegroundColor Green }
if ($found.Count -lt $urls.Count) { Write-Host "Bazi tuneller acilamadi; kayitlar: $Logs" -ForegroundColor Yellow }
Write-Host ""
Write-Host "Ilk acilista Turkce model ~30 sn yuklenir. Linkleri telefona gonderin; bu pencereleri kapatmayin."
