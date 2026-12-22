$projectFolder = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $projectFolder
$pythonCommand = Get-Command python -ErrorAction SilentlyContinue
if ($pythonCommand) {
    & $pythonCommand.Source run.py serve
} else {
    $pythonCandidate = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
    if (Test-Path -LiteralPath $pythonCandidate) {
        & $pythonCandidate run.py serve
    } else {
        Write-Error 'Install Python 3.11 or newer, then run python run.py serve in this folder.'
    }
}
