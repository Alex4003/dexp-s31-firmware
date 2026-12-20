$ErrorActionPreference = 'Stop'
$taskRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
Push-Location $taskRoot
try {
    $env:ZIG_GLOBAL_CACHE_DIR = (Join-Path $taskRoot 'work/toolchain/zig-cache')
    $env:ZIG_LOCAL_CACHE_DIR = (Join-Path $taskRoot 'work/toolchain/zig-local')
    & 'work/toolchain/ziglang/zig.exe' cc -target arm-freestanding-eabi -mcpu=arm926ej_s -marm -mfloat-abi=soft -Oz -fno-inline-functions -fno-jump-tables -fno-unwind-tables -ffunction-sections -fdata-sections -fno-stack-protector -ffreestanding -c work/menu-editor/customization/runtime.c -o work/menu-editor/customization/runtime.o
    if ($LASTEXITCODE -ne 0) { throw 'ARM compilation failed' }
} finally { Pop-Location }
