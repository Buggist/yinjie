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
        throw "Missing tools/ffmpeg.exe. Run tools/prepare_ffmpeg.ps1 first."
    }
    if (-not $SkipTests) {
        Invoke-NativeCommand "python" @("-X", "utf8", "-m", "unittest", "discover", "-s", "tests", "-v")
    }

    Invoke-NativeCommand "python" @("-X", "utf8", "-m", "PyInstaller", "--noconfirm", "--clean", "音阶.spec")

    $portable = Join-Path $root "dist\音阶-portable"
    Copy-Item -Path (Join-Path $root "LICENSE"), (Join-Path $root "SOURCE.md"), (Join-Path $root "THIRD_PARTY_NOTICES.txt") -Destination $portable -Force
    Copy-Item -Path (Join-Path $root "licenses") -Destination $portable -Recurse -Force
    $zip = Join-Path $root "dist\音阶-1.0.0-免安装版.zip"
    if (Test-Path $zip) { Remove-Item -Force $zip }
    Compress-Archive -Path $portable -DestinationPath $zip -CompressionLevel Optimal

    $compiler = Join-Path $root "tools\InnoSetup\ISCC.exe"
    if (-not $SkipInstaller) {
        if (-not (Test-Path $compiler)) {
            throw "Missing Inno Setup compiler. Install it or pass -SkipInstaller."
        }
        Invoke-NativeCommand $compiler @("installer.iss")
    }

    Invoke-NativeCommand "python" @("-X", "utf8", "tools\verify_delivery.py", (Join-Path $portable "音阶.exe"))
    Write-Host "Build complete: $zip"
}
finally {
    Pop-Location
}
