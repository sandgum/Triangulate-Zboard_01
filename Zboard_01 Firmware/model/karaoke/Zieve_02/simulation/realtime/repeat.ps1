# Local ESP-EMU only. No attached board, network relay, or flash commands.
param([string]$Simulator=(Join-Path $PSScriptRoot '../s31-sim'),
      [string]$Python="$HOME/AppData/Local/Temp/zb01-stems/env/Scripts/python.exe")
$ErrorActionPreference='Stop'
$Simulator=(Resolve-Path $Simulator).Path
$out=Join-Path $PSScriptRoot ("replay-"+(Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -Path $out -ItemType Directory | Out-Null
foreach($name in 'scalar.csv','budget.py','radio_budget.py'){
    Copy-Item (Join-Path $PSScriptRoot $name) $out
}
Push-Location $Simulator
try {
    foreach($job in @(
       @{name='extended';build='build';app='build/zieve_bench.bin';seconds=300},
       @{name='station';build='full/build';app='station.bin';seconds=85},
       @{name='app';build='full/build';app='full/build/zboard_01.bin';seconds=85})){
        $log=Join-Path $out ($job.name+'.log')
        $build=Join-Path $PSScriptRoot $job.build
        $app=Join-Path $PSScriptRoot $job.app
        & node --permission --allow-fs-read="$Simulator" --allow-fs-read="$PSScriptRoot" emulate.mjs $build $app $job.seconds *> $log
        if ($LASTEXITCODE) {throw "Emulation failed. See $log"}
    }
    Set-Location $out
    foreach($script in 'budget.py','radio_budget.py'){
        & $Python $script
        if ($LASTEXITCODE) {throw "Check failed in $script"}
    }
    Write-Output $out
} finally {
    Pop-Location
}
