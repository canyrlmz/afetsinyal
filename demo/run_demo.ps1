# HumAID tez demosu — çift tıklama yerine PowerShell'de:  D:\HumAID\humaid_agent\demo\run_demo.ps1
# Tarayıcıda http://localhost:8501 açılır. Kapatmak için bu pencerede Ctrl+C.
. (Join-Path (Split-Path -Parent $PSScriptRoot) "scripts\env_local.ps1")
streamlit run (Join-Path $PSScriptRoot "app.py") --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
