param([string]$work,[string]$folder)
$ErrorActionPreference="Stop"
$new=Join-Path $work 'fill'
$env:ESP_IDF_VERSION='6.3.0'
$t="$HOME/AppData/Local/Temp/zb01-toolchain"
$env:IDF_TOOLS_PATH=$t
$env:IDF_PATH="$HOME/AppData/Local/Temp/zb01-idf-s31"
$env:IDF_PYTHON_ENV_PATH="$t/python_env/idf6.3_py3.12_env"
$env:IDF_COMPONENT_MANAGER='1'
$env:IDF_TARGET='esp32s31'
$env:ESP_ROM_ELF_DIR=(Get-ChildItem "$t/tools/esp-rom-elfs" -Directory | Select-Object -First 1).FullName
$env:PATH="$env:IDF_PYTHON_ENV_PATH/Scripts;$t/tools/ccache/4.12.1/ccache-4.12.1-windows-x86_64;$t/tools/ninja/1.12.1;$t/tools/cmake/4.0.3/bin;$t/tools/riscv32-esp-elf/esp-16.2.0_20261109/riscv32-esp-elf/bin;$env:PATH"
$py="$env:IDF_PYTHON_ENV_PATH/Scripts/python.exe"
Set-Location "$work/trial"
$backup=Join-Path $new 'trial-backup'
New-Item -ItemType Directory -Path $backup -Force | Out-Null
$files=@('separator.c','separator.h','stereo.inc','offsets.h','quant.inc')
foreach ($file in $files){Copy-Item -LiteralPath "main/$file" -Destination $backup}
try {
    & $py "$work/karaoke/stable/stage_int8.py" "$folder" "$work/trial/main"
    if($LASTEXITCODE){throw 'staging failed'}
    & ninja.exe -C build -j 6 *> "$new/build.log"
    if($LASTEXITCODE){throw 'link failed'}
    Copy-Item "build/zboard_01.bin" "$folder/zboard_01-Zieve_03.bin"
    & $py -m esptool --chip esp32s31 image-info "$folder/zboard_01-Zieve_03.bin" *> "$new/info.log"
    if($LASTEXITCODE){throw 'validation failed'}
    & $py -c "from pathlib import Path; import sys; d=Path(sys.argv[1]); data=(d/'zboard_01-Zieve_03.bin').read_bytes(); assert len(data)<0x7f0000 and data.count((d/'w8.bin').read_bytes())==1; print(len(data),'bytes verified')" "$folder"
    if($LASTEXITCODE){throw 'weight check failed'}
} finally {
    foreach ($file in $files){Copy-Item -LiteralPath "$backup/$file" -Destination "main/$file"}
    & ninja.exe -C build -j 6 *> "$new/restore-build.log"
    if($LASTEXITCODE){throw 'trial restore build failed'}
}


