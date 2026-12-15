param([switch]$TestAudio)
$ErrorActionPreference = "Stop"
$firmware = Split-Path -Parent $PSScriptRoot
$dest = Join-Path $firmware "build/artifacts/steady"
$stage = Join-Path ([System.IO.Path]::GetTempPath()) ("ZboardLive-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $stage -Force | Out-Null
New-Item -ItemType Directory -Path $dest -Force | Out-Null
foreach ($name in "build.cmd","audio.hpp","route.hpp","test.cpp","ZboardLive.cpp") {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $stage
}
foreach ($name in "separator.c","separator.h","stereo.inc","restore.inc") {
    Copy-Item -LiteralPath (Join-Path $firmware "main/$name") -Destination $stage
}
Copy-Item -LiteralPath (Join-Path $firmware "model/final-1394/full_mix_refined.h") -Destination (Join-Path $stage "delayed_weights.h")
Copy-Item -LiteralPath (Join-Path $firmware "model/karaoke/karaoke_weights.h") -Destination $stage
Copy-Item -LiteralPath (Join-Path $firmware "model/karaoke/stable/restore_weights.h") -Destination $stage
Push-Location -LiteralPath $stage
try {
    & .\build.cmd ZboardLive
    if ($LASTEXITCODE) { throw "Zboard Live build failed" }
    Copy-Item -LiteralPath .\ZboardLive.exe -Destination $dest
    if ($TestAudio) {
        & .\build.cmd test
        if ($LASTEXITCODE) { throw "Audio test build failed" }
        & .\test.exe
        if ($LASTEXITCODE) { throw "Audio test failed" }
    }
} finally {
    Pop-Location
}
Write-Output (Join-Path $dest "ZboardLive.exe")
