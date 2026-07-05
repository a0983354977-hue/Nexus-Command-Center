# Nexus Command Entry Script
# This script automatically detects the current working directory and routes to the appropriate config

# Get the current working directory where nexus command is executed
$workdir = Get-Location
$workdirPath = $workdir.Path

# Check if nexus.yaml exists in current directory
$localConfig = Join-Path $workdirPath "nexus.yaml"
$defaultConfig = Join-Path $PSScriptRoot "..\profiles\default.yaml"

if (Test-Path $localConfig) {
    $configPath = $localConfig
} else {
    $configPath = $defaultConfig
}

# Get the path to registry.py
$registryPath = Join-Path $PSScriptRoot "..\.meta\registry.py"

# Build Python command with all arguments forwarded
$pythonArgs = @(
    $registryPath
    "--workdir", $workdirPath
    "--config", $configPath
) + $args

# Execute registry.py with Python
& python @pythonArgs
