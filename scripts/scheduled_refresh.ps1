$ErrorActionPreference = "Stop"

Set-Location "E:\macro-terminal"

& "E:\macro-terminal\.venv\Scripts\python.exe" `
    "E:\macro-terminal\scripts\run_pipeline.py" `
    --start-year 1960 `
    --end-year 2026

exit $LASTEXITCODE