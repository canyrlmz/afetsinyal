# HumAID yerel ortamı (Windows PowerShell). Kullanım:  . D:\HumAID\humaid_agent\scripts\env_local.ps1
# Kalıcı sistem/kullanıcı ayarı değiştirmez; yalnızca bu PowerShell oturumunun değişkenlerini ayarlar.
$HumaidRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)        # ...\humaid_agent\scripts → kök
$env:HUMAID_ROOT        = $HumaidRoot
$env:HUMAID_RESULTS_DIR = Join-Path $HumaidRoot "results\baseline_v2"
$env:HUMAID_RUNS_DIR    = Join-Path $HumaidRoot "experiments"
$env:HF_HOME            = Join-Path $HumaidRoot "cache"                    # model + veri önbelleği (C: değil)
$env:HF_HUB_DISABLE_TELEMETRY = "1"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"                               # Windows: sembolik bağ yok, kopya kullanılır
$env:PYTHONUTF8         = "1"                                              # Windows cp1254 kodlama hatalarını önler
$env:TOKENIZERS_PARALLELISM = "false"
& (Join-Path $HumaidRoot ".venv\Scripts\Activate.ps1")
Write-Host "HumAID kök: $HumaidRoot | HF_HOME: $env:HF_HOME | deneyler: $env:HUMAID_RUNS_DIR"
