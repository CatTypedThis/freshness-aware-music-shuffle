<#
.SYNOPSIS
    Runs the connected tracer on a headless emulator, testbed package only (ticket 19).

.DESCRIPTION
    Boots the Android 17 emulator without a window, installs the testbed debug
    APK, pushes the disposable tones, runs the two instrumentation phases with a
    real process stop between them, pulls the exported package and verifies it
    in a fresh Python process. It writes mobile/build/reports/19-tracer-run.json.

    It never selects a physical device: the serial must be an emulator's. An
    emulator run is not proof of phone audio; the phone rows stay pending until
    they are observed on the phone. No foreground application is taken over.

    Prerequisites, each reported by name when absent:
        mobile/.local/env.json               (bootstrap.ps1 -Prepare -WithEmulator)
        the emulator and system image        (same)
        the testbed debug APK                (build.ps1 -Tasks @(':androidApp:assembleTestbedDebug',
                                               ':androidApp:assembleTestbedDebugAndroidTest'))
        mobile/build/test-media              (make_tracer_media.py)

    Run from the repository root:
        powershell -NoProfile -ExecutionPolicy Bypass -File mobile/tools/tracer_run.ps1

.PARAMETER Avd
    The Android virtual device to create or reuse.
.PARAMETER Serial
    The emulator serial to use. Must start with "emulator-".
.PARAMETER Media
    The directory of disposable tones with its manifest.json.
.PARAMETER Apk
    The testbed debug APK.
.PARAMETER KeepEmulator
    Leave the emulator running at the end.

.EXITCODES
    0  every step ran and the package verified with full replay
    1  a step failed; the report names it
    2  a named prerequisite is missing
#>
[CmdletBinding()]
param(
    [string]$Avd = 'freshshuffle-tracer',
    [string]$Serial = 'emulator-5554',
    [string]$Media = 'mobile\build\test-media',
    [string]$Apk = 'mobile\androidApp\build\outputs\apk\testbed\debug\androidApp-testbed-debug.apk',
    [switch]$KeepEmulator
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$global:LASTEXITCODE = 0

$MobileRoot = Split-Path -Parent $PSScriptRoot
$RepoRoot = Split-Path -Parent $MobileRoot
$ReportRoot = Join-Path $MobileRoot 'build\reports'
$EvidenceRoot = Join-Path $MobileRoot 'build\evidence'
$Package = 'org.kirill.freshshuffle.testapp'
$TestRunner = "$Package.test/androidx.test.runner.AndroidJUnitRunner"
$DeviceMedia = '/sdcard/Music/FreshShuffleTracer'
$DeviceExport = '/sdcard/Download/freshshuffle-evidence-testbed.zip'

$script:steps = New-Object System.Collections.ArrayList
$script:emulatorProcess = $null

function Fail([string]$message) {
    [Console]::Error.WriteLine("tracer_run: $message")
    exit 1
}

function Invoke-Native([string]$exe, [string[]]$argumentList, [hashtable]$environment = @{}, [string]$stdin = '') {
    $ErrorActionPreference = 'Continue'
    $saved = @{}
    foreach ($key in $environment.Keys) {
        $saved[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
        [Environment]::SetEnvironmentVariable($key, [string]$environment[$key], 'Process')
    }
    try {
        if ($stdin -ne '') { $lines = $stdin | & $exe @argumentList 2>&1 | ForEach-Object { "$_" } }
        else { $lines = & $exe @argumentList 2>&1 | ForEach-Object { "$_" } }
        return [ordered]@{ exit_code = $LASTEXITCODE; text = (@($lines) -join "`n") }
    } finally {
        foreach ($key in $saved.Keys) { [Environment]::SetEnvironmentVariable($key, $saved[$key], 'Process') }
    }
}

function Add-Step([string]$name, $result) {
    [void]$script:steps.Add([ordered]@{ step = $name; exit_code = $result.exit_code; output = $result.text })
    if ($result.exit_code -ne 0) { throw "step '$name' failed ($($result.exit_code)): $($result.text)" }
}

if (-not $Serial.StartsWith('emulator-')) { Fail "serial '$Serial' is not an emulator. Scripted runs never target a physical device." }

# --- prerequisites -----------------------------------------------------------

$missing = New-Object System.Collections.ArrayList
$envPath = Join-Path $MobileRoot '.local\env.json'
if (-not (Test-Path -LiteralPath $envPath)) { [void]$missing.Add('mobile/.local/env.json: run bootstrap.ps1 -Prepare -WithEmulator') }
$toolchain = $null
if (Test-Path -LiteralPath $envPath) { $toolchain = Get-Content -LiteralPath $envPath -Raw -Encoding UTF8 | ConvertFrom-Json }
$sdk = if ($toolchain) { [string]$toolchain.android_sdk_root } else { '' }
$emulator = if ($sdk) { Join-Path $sdk 'emulator\emulator.exe' } else { '' }
$adb = if ($sdk) { Join-Path $sdk 'platform-tools\adb.exe' } else { '' }
$avdmanager = if ($sdk) { Join-Path $sdk 'cmdline-tools\latest\bin\avdmanager.bat' } else { '' }
if (-not $emulator -or -not (Test-Path -LiteralPath $emulator)) { [void]$missing.Add('SDK emulator: bootstrap.ps1 -Prepare -WithEmulator') }
if (-not $adb -or -not (Test-Path -LiteralPath $adb)) { [void]$missing.Add('SDK platform-tools: bootstrap.ps1 -Prepare') }
if (-not $avdmanager -or -not (Test-Path -LiteralPath $avdmanager)) { [void]$missing.Add('SDK command-line tools: bootstrap.ps1 -Prepare') }
$imageDirectory = if ($sdk) { Join-Path $sdk 'system-images\android-37.0\default\x86_64' } else { '' }
if (-not $imageDirectory -or -not (Test-Path -LiteralPath (Join-Path $imageDirectory 'system.img'))) { [void]$missing.Add('system-images;android-37.0;default;x86_64: bootstrap.ps1 -Prepare -WithEmulator') }
$apkPath = [IO.Path]::GetFullPath((Join-Path $RepoRoot $Apk))
if (-not (Test-Path -LiteralPath $apkPath)) { [void]$missing.Add("$Apk : build.ps1 -Tasks @(':androidApp:assembleTestbedDebug', ':androidApp:assembleTestbedDebugAndroidTest')") }
$mediaPath = [IO.Path]::GetFullPath((Join-Path $RepoRoot $Media))
if (-not (Test-Path -LiteralPath (Join-Path $mediaPath 'manifest.json'))) { [void]$missing.Add("$Media : make_tracer_media.py --out $Media") }
if ($missing.Count -gt 0) {
    foreach ($item in $missing) { [Console]::Error.WriteLine("tracer_run: missing prerequisite: $item") }
    exit 2
}

$java = [string]$toolchain.java_home
$environment = @{ JAVA_HOME = $java; ANDROID_HOME = $sdk; ANDROID_SDK_ROOT = $sdk; ANDROID_USER_HOME = (Join-Path $MobileRoot '.local\android-user-home') }

$report = [ordered]@{
    schema = 'tracer-run/1'
    started_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
    package = $Package
    apk = [ordered]@{ path = $Apk.Replace('\', '/'); sha256 = (Get-FileHash -LiteralPath $apkPath -Algorithm SHA256).Hash.ToLowerInvariant(); bytes = (Get-Item -LiteralPath $apkPath).Length }
    emulator_only = $true
    device = [ordered]@{}
    steps = $script:steps
    export = $null
    verification = $null
    ok = $false
}

$exitCode = 1
try {
    # 1. Accelerator: an emulator without one is not usable evidence.
    Add-Step 'emulator -accel-check' (Invoke-Native $emulator @('-accel-check') $environment)

    # 2. The device exists once and is reused.
    $list = Invoke-Native $avdmanager @('list', 'avd') $environment
    if ($list.text -notmatch [regex]::Escape("Name: $Avd")) {
        Add-Step 'avdmanager create' (Invoke-Native $avdmanager @('create', 'avd', '--force', '--name', $Avd, '--package', 'system-images;android-37.0;default;x86_64') $environment "n`n")
    }

    # 3. Boot headless: no window, no audio device, nothing on the user's screen.
    $port = [int]($Serial -replace '^emulator-', '')
    $arguments = @('-avd', $Avd, '-no-window', '-no-audio', '-no-boot-anim', '-no-snapshot', '-gpu', 'swiftshader_indirect', '-port', "$port")
    $script:emulatorProcess = Start-Process -FilePath $emulator -ArgumentList $arguments -PassThru -WindowStyle Hidden
    [void]$script:steps.Add([ordered]@{ step = 'emulator boot (headless)'; exit_code = 0; output = "pid $($script:emulatorProcess.Id)" })
    Add-Step 'adb wait-for-device' (Invoke-Native $adb @('-s', $Serial, 'wait-for-device') $environment)
    $booted = $false
    foreach ($i in 1..120) {
        $state = Invoke-Native $adb @('-s', $Serial, 'shell', 'getprop', 'sys.boot_completed') $environment
        if ($state.text.Trim() -eq '1') { $booted = $true; break }
        Start-Sleep -Seconds 5
    }
    if (-not $booted) { throw 'the emulator did not finish booting within 10 minutes' }
    $facts = [ordered]@{}
    foreach ($prop in @('ro.product.model', 'ro.build.version.release', 'ro.build.version.sdk', 'ro.build.version.minor', 'ro.product.cpu.abi')) {
        $value = Invoke-Native $adb @('-s', $Serial, 'shell', 'getprop', $prop) $environment
        $facts[$prop] = $value.text.Trim()
    }
    $report['device'] = $facts

    # 4. Install and push. The tones are checked against their manifest afterwards.
    Add-Step 'adb install' (Invoke-Native $adb @('-s', $Serial, 'install', '-r', $apkPath) $environment)
    Add-Step 'adb shell mkdir' (Invoke-Native $adb @('-s', $Serial, 'shell', 'mkdir', '-p', $DeviceMedia) $environment)
    $manifest = Get-Content -LiteralPath (Join-Path $mediaPath 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($file in Get-ChildItem -LiteralPath $mediaPath -Filter '*.mp3' -File | Where-Object { $_.Name -ne 'tone-01-retagged.mp3' }) {
        Add-Step "adb push $($file.Name)" (Invoke-Native $adb @('-s', $Serial, 'push', $file.FullName, "$DeviceMedia/$($file.Name)") $environment)
    }
    $checksums = Invoke-Native $adb @('-s', $Serial, 'shell', 'cd', $DeviceMedia, '&&', 'sha256sum', '*.mp3') $environment
    foreach ($property in $manifest.files.PSObject.Properties) {
        if ($property.Name -eq 'tone-01-retagged.mp3') { continue }
        if ($checksums.text -notmatch [string]$property.Value.sha256) { throw "the device copy of $($property.Name) does not match the generated digest" }
    }

    # 5. Phase one: record the slice in one process.
    $record = Invoke-Native $adb @('-s', $Serial, 'shell', 'am', 'instrument', '-w', '-r', '-e', 'tracerPhase', 'record', '-e', 'tracerMediaDir', $DeviceMedia, '-e', 'class', 'org.kirill.freshshuffle.TracerInstrumentedTest#recordTheConnectedSlice', $TestRunner) $environment
    [void]$script:steps.Add([ordered]@{ step = 'instrument record'; exit_code = $record.exit_code; output = $record.text })
    if ($record.text -notmatch 'OK \(1 test\)') { throw "the record phase did not pass: $($record.text)" }

    # 6. A real process stop, then phase two proves the restart and exports.
    Add-Step 'am force-stop' (Invoke-Native $adb @('-s', $Serial, 'shell', 'am', 'force-stop', $Package) $environment)
    $restart = Invoke-Native $adb @('-s', $Serial, 'shell', 'am', 'instrument', '-w', '-r', '-e', 'tracerPhase', 'restart', '-e', 'tracerMediaDir', $DeviceMedia, '-e', 'tracerMissingFile', "$DeviceMedia/tone-01.mp3", '-e', 'class', 'org.kirill.freshshuffle.TracerInstrumentedTest#aLostProcessRestoresTheQueuePausedAndTheEvidenceExports', $TestRunner) $environment
    [void]$script:steps.Add([ordered]@{ step = 'instrument restart'; exit_code = $restart.exit_code; output = $restart.text })
    if ($restart.text -notmatch 'OK \(1 test\)') { throw "the restart phase did not pass: $($restart.text)" }

    # 7. Transfer the package by bridge and verify it in a fresh Python process.
    if (-not (Test-Path -LiteralPath $EvidenceRoot)) { New-Item -ItemType Directory -Path $EvidenceRoot -Force | Out-Null }
    $local = Join-Path $EvidenceRoot 'tracer.zip'
    if (Test-Path -LiteralPath $local) { Remove-Item -LiteralPath $local -Force }
    Add-Step 'adb pull export' (Invoke-Native $adb @('-s', $Serial, 'pull', $DeviceExport, $local) $environment)
    $report['export'] = [ordered]@{ path = 'mobile/build/evidence/tracer.zip'; sha256 = (Get-FileHash -LiteralPath $local -Algorithm SHA256).Hash.ToLowerInvariant(); bytes = (Get-Item -LiteralPath $local).Length }
    $verify = Invoke-Native (Get-Command python.exe | Select-Object -First 1).Source @('mobile/tools/verify_export.py', '--package', 'mobile/build/evidence/tracer.zip', '--require-full', '--out', 'mobile/build/reports/tracer-replay.json')
    [void]$script:steps.Add([ordered]@{ step = 'verify_export (fresh process)'; exit_code = $verify.exit_code; output = $verify.text })
    $report['verification'] = Get-Content -LiteralPath (Join-Path $ReportRoot 'tracer-replay.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($verify.exit_code -ne 0) { throw "the exported package did not verify with full replay (exit $($verify.exit_code))" }
    $report['ok'] = $true
    $exitCode = 0
} catch {
    $report['failure'] = $_.Exception.Message
    [Console]::Error.WriteLine("tracer_run: $($_.Exception.Message)")
} finally {
    if ($script:emulatorProcess -and -not $KeepEmulator) {
        try { [void](Invoke-Native $adb @('-s', $Serial, 'emu', 'kill') $environment) } catch { }
        Start-Sleep -Seconds 5
        if (-not $script:emulatorProcess.HasExited) { try { $script:emulatorProcess.Kill() } catch { } }
    }
    $report['finished_utc'] = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
    if (-not (Test-Path -LiteralPath $ReportRoot)) { New-Item -ItemType Directory -Path $ReportRoot -Force | Out-Null }
    [IO.File]::WriteAllText((Join-Path $ReportRoot '19-tracer-run.json'), (($report | ConvertTo-Json -Depth 12) + "`n"), (New-Object Text.UTF8Encoding($false)))
}
exit $exitCode
