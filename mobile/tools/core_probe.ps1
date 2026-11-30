<#
.SYNOPSIS
    Compiles the shared core and runs its JVM tests before the Android SDK exists (ticket 19).

.DESCRIPTION
    mobile/core applies the Android library plugin, so the required :core:jvmTest
    cannot be configured until the Android SDK is installed, which waits on the
    user's license decision. This runs the same commonMain, commonTest and
    jvmTest sources as a plain Kotlin/JVM project in mobile/tools/core-probe,
    through the committed wrapper and the JDK that bootstrap.ps1 -Prepare put
    under mobile/.local (the JDK step needs no license acceptance).

    It is an interim check, not the required one: it proves only that the port
    compiles and replays the committed fixtures.

    Run from the repository root:
        powershell -NoProfile -ExecutionPolicy Bypass -File mobile/tools/core_probe.ps1
        powershell -NoProfile -ExecutionPolicy Bypass -File mobile/tools/core_probe.ps1 -GradleArguments @('test', '--tests', '*PortableFixtureTest')

.PARAMETER GradleArguments
    What to pass to the wrapper after the project directory. Defaults to the test task.

.EXITCODES
    The Gradle exit code; 2 when the JDK has not been prepared.
#>
[CmdletBinding()]
param(
    [string[]]$GradleArguments = @('test', '--console=plain')
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$MobileRoot = Split-Path -Parent $PSScriptRoot
$LocalRoot = Join-Path $MobileRoot '.local'
$Wrapper = Join-Path $MobileRoot 'gradlew.bat'

$lock = Get-Content -LiteralPath (Join-Path $MobileRoot 'toolchain.lock.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$javaHome = Join-Path $LocalRoot ([string]$lock.jdk.directory)
if (-not (Test-Path -LiteralPath (Join-Path $javaHome 'bin\java.exe'))) {
    [Console]::Error.WriteLine('core_probe: the pinned JDK is not under mobile/.local; run mobile/tools/bootstrap.ps1 -Prepare (its JDK step needs no license)')
    exit 2
}
if (-not (Test-Path -LiteralPath $Wrapper)) {
    [Console]::Error.WriteLine("core_probe: the committed wrapper is missing: $Wrapper")
    exit 2
}

# Process-only environment: nothing here reaches the user's or machine's settings.
$env:JAVA_HOME = $javaHome
$env:GRADLE_USER_HOME = Join-Path $LocalRoot 'gradle-home'
$env:ANDROID_USER_HOME = Join-Path $LocalRoot 'android-user-home'
$env:PATH = (Join-Path $env:JAVA_HOME 'bin') + [IO.Path]::PathSeparator + $env:PATH

$arguments = @('-p', 'tools\core-probe') + @($GradleArguments)
Write-Output ("core_probe: gradlew " + ($arguments -join ' '))
Push-Location $MobileRoot
try {
    & $Wrapper @arguments
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $code
