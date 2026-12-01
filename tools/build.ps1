param(
    [switch]$SkipInstaller,
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"

function Invoke-NativeCommand {
    param([string]$FilePath, [string[]]$Arguments)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $FilePath @Arguments
        $code = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previous
    }
    if ($code -ne 0) { throw "$FilePath failed with exit code $code" }
}

$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $engine = Join-Path $root "tools\ffmpeg.exe"
    if (-not (Test-Path $engine)) {
        throw "Missing tools/ffmpeg.exe. Run tools/prepare_ffmpeg.ps1 first. It is only used for tests and the packaged self-test; it is never shipped inside the package."
    }
    if (-not $SkipTests) {
        Invoke-NativeCommand "python" @("-X", "utf8", "-m", "unittest", "discover", "-s", "tests", "-v")
    }

    Invoke-NativeCommand "python" @("-X", "utf8", "-m", "PyInstaller", "--noconfirm", "--clean", "音阶.spec")

    $portable = Join-Path $root "dist\音阶-portable"
    Copy-Item -Path (Join-Path $root "LICENSE"), (Join-Path $root "SOURCE.md"), (Join-Path $root "THIRD_PARTY_NOTICES.txt") -Destination $portable -Force
    Copy-Item -Path (Join-Path $root "licenses") -Destination $portable -Recurse -Force

    # Verify the frozen build the way a user would run it: FFmpeg dropped next to the app.
    $shipped = Join-Path $portable "ffmpeg.exe"
    Copy-Item -Path $engine -Destination $shipped -Force
    try {
        Invoke-NativeCommand "python" @("-X", "utf8", "tools\verify_delivery.py", (Join-Path $portable "音阶.exe"))
    } finally {
        Remove-Item -Force $shipped -ErrorAction SilentlyContinue
    }

    # A bundled engine would re-create the GPL corresponding-source obligation.
    $leaked = @(Get-ChildItem -Path $portable -Recurse -Filter "ffmpeg.exe" -ErrorAction SilentlyContinue)
    if ($leaked.Count -gt 0) {
        throw "Package must not contain FFmpeg: $($leaked.FullName -join ', ')"
    }
    $zip = Join-Path $root "dist\音阶-1.1.0-免安装版.zip"
    if (Test-Path $zip) { Remove-Item -Force $zip }
    Compress-Archive -Path $portable -DestinationPath $zip -CompressionLevel Optimal

    $compiler = Join-Path $root "tools\InnoSetup\ISCC.exe"
    if (-not $SkipInstaller) {
        if (-not (Test-Path $compiler)) {
            throw "Missing Inno Setup compiler. Install it or pass -SkipInstaller."
        }
        Invoke-NativeCommand $compiler @("installer.iss")
    }

    Write-Host "Build complete: $zip"
}
finally {
    Pop-Location
}
