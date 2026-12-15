param([switch]$Clean)
$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir
$BuildInfo = Get-Content -LiteralPath (Join-Path $ProjectDir "embedded_serial_studio\build_info.py") -Raw
if ($BuildInfo -notmatch 'APP_VERSION\s*=\s*"([^"]+)"') {
    throw "Could not read APP_VERSION from embedded_serial_studio\build_info.py"
}
$AppVersion = $Matches[1]
$BuildDir = Join-Path $ProjectDir "build\v$AppVersion"
$DistDir = Join-Path $ProjectDir "dist\v$AppVersion"
if ($Clean) {
    foreach ($Target in @($BuildDir, $DistDir)) {
        $ResolvedTarget = [System.IO.Path]::GetFullPath($Target)
        if (-not $ResolvedTarget.StartsWith($ProjectDir, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "Refusing to clean a path outside the project directory: $ResolvedTarget"
        }
        if (Test-Path -LiteralPath $ResolvedTarget) {
            Remove-Item -LiteralPath $ResolvedTarget -Recurse -Force
        }
    }
}
$PyInstallerArgs = @(
    "--noconfirm", "--clean", "--workpath", $BuildDir, "--distpath", $DistDir,
    (Join-Path $ProjectDir "EmbeddedSerialStudio.spec")
)
& python -m PyInstaller @PyInstallerArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }
$BundleDir = Join-Path $DistDir "EmbeddedSerialStudio"
$InternalDir = Join-Path $BundleDir "_internal"
$PySideModulePath = (& python -c "import PySide6; print(PySide6.__file__)")
if ($LASTEXITCODE -ne 0 -or -not $PySideModulePath) {
    throw "Could not locate the PySide6 runtime files used by the build Python."
}
$PySideRuntimeDir = Split-Path -Parent $PySideModulePath.Trim()
$RuntimeDllNames = @(
    "concrt140.dll", "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll",
    "msvcp140_codecvt_ids.dll", "vccorlib140.dll", "vcruntime140.dll", "vcruntime140_1.dll"
)
foreach ($RuntimeDll in $RuntimeDllNames) {
    $RuntimeSource = Join-Path $PySideRuntimeDir $RuntimeDll
    if (-not (Test-Path -LiteralPath $RuntimeSource)) {
        throw "PySide6 runtime dependency was not collected: $RuntimeSource"
    }
    Copy-Item -LiteralPath $RuntimeSource -Destination (Join-Path $InternalDir $RuntimeDll) -Force
    $SourceVersion = [Diagnostics.FileVersionInfo]::GetVersionInfo($RuntimeSource).FileVersion
    $BundleVersion = [Diagnostics.FileVersionInfo]::GetVersionInfo((Join-Path $InternalDir $RuntimeDll)).FileVersion
    if ($SourceVersion -ne $BundleVersion) {
        throw "Runtime version mismatch for ${RuntimeDll}: expected $SourceVersion, found $BundleVersion"
    }
}
Copy-Item -LiteralPath (Join-Path $ProjectDir "README.md") -Destination (Join-Path $BundleDir "README.md") -Force
Write-Host "Built: $(Join-Path $BundleDir 'EmbeddedSerialStudio.exe')"
