# Start local stack: API + Next.js + proxy + ngrok (one public URL).
$ErrorActionPreference = "Stop"
$Root = "C:\Internship\Verxeon\CV-Project"

Write-Host "Starting FastAPI on :8000 ..."
Start-Process powershell -ArgumentList @(
  "-NoExit", "-Command",
  "cd $Root\backend; python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
)

Write-Host "Starting Next.js on :3000 ..."
Start-Process powershell -ArgumentList @(
  "-NoExit", "-Command",
  "cd $Root\frontend; npm run dev"
)

Start-Sleep -Seconds 4

Write-Host "Starting dev proxy on :8080 ..."
Start-Process powershell -ArgumentList @(
  "-NoExit", "-Command",
  "cd $Root; python scripts\dev_proxy.py"
)

Start-Sleep -Seconds 2

Write-Host "Starting ngrok -> :8080 ..."
Start-Process powershell -ArgumentList @(
  "-NoExit", "-Command",
  "ngrok start --all --config `"$env:LOCALAPPDATA\ngrok\ngrok.yml`" --config `"$Root\scripts\ngrok-dev.yml`""
)

Write-Host ""
Write-Host "Public:  https://wavy-bundle-clover.ngrok-free.dev"
Write-Host "Local:   http://localhost:3000  (UI)  http://localhost:8000/docs (API)"
Write-Host "Login:   admin@example.com / admin123  (register once if DB is fresh)"
