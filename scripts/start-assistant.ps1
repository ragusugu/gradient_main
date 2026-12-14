param([switch]$Indexer, [int]$Port = 8020)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repoRoot
$taskPython = Join-Path $repoRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $taskPython)) {
    throw 'Run uv sync --group assistant --group demo --extra openai first.'
}
if ($Indexer) {
    & $taskPython -m demo.assistant.worker
} else {
    & $taskPython -m uvicorn demo.assistant.api:app --host 127.0.0.1 --port $Port
}
exit $LASTEXITCODE
