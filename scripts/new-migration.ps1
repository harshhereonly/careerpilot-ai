# Drafts an Alembic migration from model changes, against a throwaway in-memory Postgres (PGlite).
# Review the generated file: autogenerate covers tables, columns and constraints, not RLS policies,
# grants or triggers (add those with app.core.migration_helpers).
# Usage: powershell -File scripts/new-migration.ps1 <revision_id> "<message>"

$ErrorActionPreference = "Stop"
if ($args.Count -lt 2) { throw "Usage: new-migration.ps1 <revision_id> <message>" }
$revId = $args[0]
$message = $args[1]
$root = Split-Path -Parent $PSScriptRoot
$toolDir = Join-Path $PSScriptRoot "test-db"
$python = Join-Path $root "backend\.venv\Scripts\python.exe"
$alembic = Join-Path $root "backend\.venv\Scripts\alembic.exe"
$port = "54331"

if (-not (Test-Path (Join-Path $toolDir "node_modules"))) {
    npm --prefix $toolDir install --no-fund --no-audit | Out-Null
}
$server = Start-Process -FilePath (Join-Path $toolDir "node_modules\.bin\pglite-server.cmd") `
    -ArgumentList "--db=memory://", "--port=$port", "--host=127.0.0.1", "--max-connections=4" `
    -PassThru -WindowStyle Hidden
try {
    $url = "postgresql://postgres@127.0.0.1:$port/postgres?sslmode=disable"
    $probe = "import psycopg, sys, time`nfor _ in range(60):`n    try:`n        psycopg.connect(sys.argv[1], connect_timeout=2).close()`n        sys.exit(0)`n    except psycopg.OperationalError:`n        time.sleep(0.5)`nsys.exit(1)"
    & $python -c $probe $url
    if ($LASTEXITCODE -ne 0) { throw "PGlite did not start" }
    $env:DATABASE_URL = $url
    Push-Location (Join-Path $root "backend")
    try {
        & $alembic upgrade head
        if ($LASTEXITCODE -ne 0) { throw "upgrade failed" }
        & $alembic revision --autogenerate --rev-id $revId -m $message
        if ($LASTEXITCODE -ne 0) { throw "autogenerate failed" }
    } finally { Pop-Location }
} finally {
    Remove-Item Env:\DATABASE_URL -ErrorAction SilentlyContinue
    & taskkill.exe /PID $server.Id /T /F 2>&1 | Out-Null
}
