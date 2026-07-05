# LLM System Deployment Script
# This script permanently installs the LLM command system on Windows

Write-Host "=" * 60 -ForegroundColor Cyan
Write-Host "LLM System Deployment" -ForegroundColor Cyan
Write-Host "=" * 60 -ForegroundColor Cyan

# Get the script directory
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$binDir = Join-Path $scriptDir "bin"
$llmScript = Join-Path $binDir "llm.ps1"

# Verify required files exist
if (-not (Test-Path $llmScript)) {
    Write-Host "Error: llm.ps1 not found at $llmScript" -ForegroundColor Red
    exit 1
}

Write-Host "`n[1/3] Adding bin directory to User PATH..." -ForegroundColor Yellow

# Get current user PATH
$currentPath = [Environment]::GetEnvironmentVariable("Path", "User")

# Check if bin directory is already in PATH
if ($currentPath -notlike "*$binDir*") {
    # Add bin directory to PATH
    $newPath = $currentPath + ";" + $binDir
    [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
    Write-Host "✓ Added $binDir to User PATH" -ForegroundColor Green
} else {
    Write-Host "✓ $binDir already in PATH" -ForegroundColor Green
}

Write-Host "`n[2/3] Adding llm function to PowerShell profile..." -ForegroundColor Yellow

# Get PowerShell profile path
$profilePath = $PROFILE
$profileDir = Split-Path -Parent $profilePath

# Create profile directory if it doesn't exist
if (-not (Test-Path $profileDir)) {
    New-Item -ItemType Directory -Force -Path $profileDir | Out-Null
    Write-Host "✓ Created profile directory: $profileDir" -ForegroundColor Green
}

# Define the llm function
$llmFunction = @"

# LLM Command Function
function llm {
    & '$llmScript' @args
}

"@

# Check if llm function already exists in profile
if (Test-Path $profilePath) {
    $profileContent = Get-Content $profilePath -Raw
    
    if ($profileContent -notmatch "function llm") {
        # Append llm function to profile
        Add-Content -Path $profilePath -Value $llmFunction
        Write-Host "✓ Added llm function to $profilePath" -ForegroundColor Green
    } else {
        Write-Host "✓ llm function already exists in profile" -ForegroundColor Green
    }
} else {
    # Create new profile with llm function
    Set-Content -Path $profilePath -Value $llmFunction
    Write-Host "✓ Created profile at $profilePath with llm function" -ForegroundColor Green
}

Write-Host "`n[3/3] Verifying installation..." -ForegroundColor Yellow

# Refresh environment variables for current session
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","User") + ";" + [System.Environment]::GetEnvironmentVariable("Path","Machine")

# Reload PowerShell profile
. $PROFILE

# Test the llm command
Write-Host "`nTesting llm --version command..." -ForegroundColor Cyan
try {
    & python $llmScript --version
    Write-Host "`n✓ Installation verification successful!" -ForegroundColor Green
} catch {
    Write-Host "`n✗ Installation verification failed. Please restart PowerShell and try again." -ForegroundColor Red
    Write-Host "Error: $_" -ForegroundColor Red
}

Write-Host "`n" + "=" * 60 -ForegroundColor Cyan
Write-Host "Deployment Complete!" -ForegroundColor Green
Write-Host "=" * 60 -ForegroundColor Cyan
Write-Host "`nNext Steps:" -ForegroundColor Yellow
Write-Host "1. Restart PowerShell to apply changes" -ForegroundColor White
Write-Host "2. Run: llm --version" -ForegroundColor White
Write-Host "3. Run: llm scan" -ForegroundColor White
Write-Host "`n" -ForegroundColor White
