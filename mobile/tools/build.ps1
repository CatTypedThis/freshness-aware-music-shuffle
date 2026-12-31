<#
.SYNOPSIS
    Runs the committed Gradle wrapper with the prepared toolchain (ticket 19).

.DESCRIPTION
    Reads the ignored mobile/.local/env.json that bootstrap.ps1 -Prepare writes,
    sets JAVA_HOME, ANDROID_HOME, GRADLE_USER_HOME and ANDROID_USER_HOME for
    this process only, and invokes mobile/gradlew.bat with working directory
    mobile/. It is a build tool, not an app launcher: it never installs, starts
    or opens anything on a device or screen.

    Invoke it directly from PowerShell with an explicit array, not through
    powershell.exe -File (which cannot carry an array parameter):

        & ./mobile/tools/build.ps1 -Tasks @(':core:jvmTest', ':sharedUi:jvmTest',
            ':androidApp:assembleTestbedDebug', ':androidApp:lintTestbedDebug')

    The host's execution policy is Restricted, so start PowerShell for it with
    powershell -NoProfile -ExecutionPolicy Bypass when a script file is blocked;
    that switch is process-only and changes no persisted policy.

.PARAMETER Tasks
    The exact Gradle tasks to run, passed through unchanged.
.PARAMETER GradleArguments
    Extra Gradle arguments appended after the tasks.
.PARAMETER Report
    Optional JSON report path under mobile/build/reports. Records the tasks,
    the exit code, and the path, size and SHA-256 of every APK the run produced.

.EXITCODES
    The Gradle exit code; 2 when the toolchain has not been prepared.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string[]]$Tasks,
    [string[]]$GradleArguments = @(),
    [string]$Report = ''
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$MobileRoot = Split-Path -Parent $PSScriptRoot
$EnvPath = Join-Path $MobileRoot '.local\env.json'
$Wrapper = Join-Path $MobileRoot 'gradlew.bat'
$ReportRoot = Join-Path $MobileRoot 'build\reports'
$ApkRoot = Join-Path $MobileRoot 'androidApp\build\outputs\apk'

if (-not (Test-Path -LiteralPath $EnvPath)) {
    [Console]::Error.WriteLine('build: the toolchain is not prepared; run mobile/tools/bootstrap.ps1 -CheckOnly, then -Prepare')
    exit 2
}
if (-not (Test-Path -LiteralPath $Wrapper)) {
    [Console]::Error.WriteLine("build: the committed wrapper is missing: $Wrapper")
    exit 2
}
$toolchain = Get-Content -LiteralPath $EnvPath -Raw -Encoding UTF8 | ConvertFrom-Json

# Process-only environment: nothing here reaches the user's or machine's settings.
$env:JAVA_HOME = [string]$toolchain.java_home
$env:GRADLE_USER_HOME = [string]$toolchain.gradle_user_home
$env:ANDROID_HOME = [string]$toolchain.android_sdk_root
$env:ANDROID_SDK_ROOT = [string]$toolchain.android_sdk_root
$env:ANDROID_USER_HOME = Join-Path $MobileRoot '.local\android-user-home'
$env:PATH = (Join-Path $env:JAVA_HOME 'bin') + [IO.Path]::PathSeparator + $env:PATH

$arguments = @($Tasks) + @($GradleArguments)
Write-Output ("build: gradlew " + ($arguments -join ' '))
$started = [DateTime]::UtcNow
Push-Location $MobileRoot
try {
    & $Wrapper @arguments
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
$elapsed = [DateTime]::UtcNow - $started

$apks = @()
if (Test-Path -LiteralPath $ApkRoot) {
    $apks = @(Get-ChildItem -LiteralPath $ApkRoot -Recurse -Filter '*.apk' -File | Sort-Object LastWriteTimeUtc -Descending | ForEach-Object {
        [ordered]@{
            path = $_.FullName.Substring($MobileRoot.Length + 1).Replace('\', '/')
            bytes = $_.Length
            sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            written_utc = $_.LastWriteTimeUtc.ToString('yyyy-MM-ddTHH:mm:ssZ')
        }
    })
}
foreach ($apk in $apks) { Write-Output ("build: apk {0} ({1} bytes) sha256 {2}" -f $apk.path, $apk.bytes, $apk.sha256) }

if ($Report -ne '') {
    $path = [IO.Path]::GetFullPath($Report)
    $allowed = [IO.Path]::GetFullPath($ReportRoot).TrimEnd('\') + '\'
    if (-not $path.StartsWith($allowed, [StringComparison]::OrdinalIgnoreCase)) { throw "-Report must be under $ReportRoot" }
    $directory = Split-Path -Parent $path
    if (-not (Test-Path -LiteralPath $directory)) { New-Item -ItemType Directory -Path $directory -Force | Out-Null }
    $record = [ordered]@{
        schema = 'build-report/1'
        started_utc = $started.ToString('yyyy-MM-ddTHH:mm:ssZ')
        elapsed_seconds = [math]::Round($elapsed.TotalSeconds, 1)
        tasks = @($Tasks)
        gradle_arguments = @($GradleArguments)
        exit_code = $code
        java_home = $env:JAVA_HOME
        android_sdk_root = $env:ANDROID_HOME
        lock_sha256 = [string]$toolchain.lock_sha256
        apks = $apks
    }
    [IO.File]::WriteAllText($path, (($record | ConvertTo-Json -Depth 6) + "`n"), (New-Object Text.UTF8Encoding($false)))
}
exit $code
