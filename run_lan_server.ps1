$ErrorActionPreference = 'Stop'

Set-Location $PSScriptRoot
& .\.venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
