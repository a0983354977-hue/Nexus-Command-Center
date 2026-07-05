$ErrorActionPreference = 'Stop'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = $scriptDir
$binDir = Join-Path $repoRoot 'bin'
$profilePath = $PROFILE

$existingPath = [Environment]::GetEnvironmentVariable('PATH', 'User')
if ($existingPath -and $existingPath -notlike "*$binDir*") {
    $newPath = $existingPath + ';' + $binDir
    [Environment]::SetEnvironmentVariable('PATH', $newPath, 'User')
}

$profileContent = if (Test-Path $profilePath) { Get-Content -Path $profilePath -Raw } else { '' }
$profileContent = $profileContent -replace "(?ms)function\s+llm\s*\{.*?\}\s*", ''
$profileContent = $profileContent -replace "(?ms)Set-Alias\s+llm.*?\r?\n", ''
$nexusScriptPath = Join-Path $binDir 'nexus.ps1'
if ($profileContent -notmatch 'function nexus') {
    $profileContent = ($profileContent.TrimEnd() + "`n`nfunction nexus { & '$nexusScriptPath' @args }`n").TrimStart()
    Set-Content -Path $profilePath -Value $profileContent -Encoding UTF8
}

$env:PATH = [Environment]::GetEnvironmentVariable('PATH', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('PATH', 'User')

Write-Host '[Nexus] Deployment complete.' -ForegroundColor Green
Write-Host '[Nexus] Use: nexus --version' -ForegroundColor Cyan
