<#
.SYNOPSIS
    Toolchain setup for the Android tracer (ticket 19, android-execution/1 section 2).

.DESCRIPTION
    Changes nothing unless -Prepare is given. Every tool it acquires goes under
    mobile/.local (ignored by Git). It never changes system Java, the system PATH
    or user-wide settings, and it never accepts legal terms on its own.

    Run from the repository root:
        powershell -NoProfile -File mobile/tools/bootstrap.ps1 -CheckOnly
        powershell -NoProfile -File mobile/tools/bootstrap.ps1 -Prepare

    -CheckOnly runs "adb devices" when an adb binary is found, which may start the
    adb server on the host. Device serials are never written to the report.

.PARAMETER CheckOnly
    Inventory the JDK, Gradle wrapper, Android SDK packages, adb, connected devices,
    hypervisor facts and unaccepted SDK terms. Modifies no tool.

.PARAMETER Prepare
    Acquire missing locked tools: JDK, Gradle, the committed wrapper, then (only
    after the Android SDK license is accepted) the command-line tools and the SDK
    packages. Paths are recorded in the ignored mobile/.local/env.json.

.PARAMETER AcceptAndroidSdkLicense
    The operator's attestation that the user has read and accepted the Android
    Software Development Kit License Agreement (https://developer.android.com/studio/terms).
    Without it, or an acceptance already recorded in the SDK, Prepare stops before
    any Android SDK component is downloaded.

.PARAMETER Out
    Optional path for the JSON report. Only mobile/build or the system temp
    directory are accepted.

.EXITCODES
    0  every pinned tool is present and verified
    2  not ready: named prerequisites are missing (no error)
    3  Prepare stopped: a user action is required (license acceptance)
    1  error (download, checksum, extraction or an unexpected failure)
#>
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$Prepare,
    [switch]$AcceptAndroidSdkLicense,
    [switch]$WithEmulator,
    [string]$Out = ''
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$global:LASTEXITCODE = 0
$script:RequireEmulator = $WithEmulator.IsPresent
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }

# --- fixed locations ---------------------------------------------------------

$MobileRoot = Split-Path -Parent $PSScriptRoot
$RepoRoot = Split-Path -Parent $MobileRoot
$LocalRoot = Join-Path $MobileRoot '.local'
$DownloadRoot = Join-Path $LocalRoot 'downloads'
$TempRoot = Join-Path $LocalRoot 'tmp'
$LockPath = Join-Path $MobileRoot 'toolchain.lock.json'
$EnvPath = Join-Path $LocalRoot 'env.json'
$ReportRoot = Join-Path $MobileRoot 'build\reports'
$Schema = 'toolchain-report/1'

function Get-UtcNow { return [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ') }

function Ensure-Directory([string]$path) {
    if (-not (Test-Path -LiteralPath $path)) { New-Item -ItemType Directory -Path $path -Force | Out-Null }
}

function Get-FileHashValue([string]$path, [string]$algorithm) {
    if (-not $path -or -not (Test-Path -LiteralPath $path -PathType Leaf)) { return $null }
    return (Get-FileHash -LiteralPath $path -Algorithm $algorithm).Hash.ToLowerInvariant()
}

function Get-Sha256([string]$path) { return Get-FileHashValue $path 'SHA256' }

# Runs a native command with process-only environment overrides, returning its
# exit code and combined output. Nothing here persists beyond the call. Native
# stderr is data, so ErrorActionPreference is relaxed for the call only.
function Invoke-Native([string]$exe, [string[]]$argumentList, [hashtable]$environment = @{}, [string]$stdin = '') {
    $ErrorActionPreference = 'Continue'
    $saved = @{}
    foreach ($key in $environment.Keys) {
        $saved[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
        [Environment]::SetEnvironmentVariable($key, [string]$environment[$key], 'Process')
    }
    try {
        if ($stdin -ne '') {
            $lines = $stdin | & $exe @argumentList 2>&1 | ForEach-Object { "$_" }
        } else {
            $lines = & $exe @argumentList 2>&1 | ForEach-Object { "$_" }
        }
        $code = $LASTEXITCODE
        return [ordered]@{ exit_code = $code; text = (@($lines) -join "`n") }
    } finally {
        foreach ($key in $saved.Keys) { [Environment]::SetEnvironmentVariable($key, $saved[$key], 'Process') }
    }
}

# --- lock --------------------------------------------------------------------

if (-not (Test-Path -LiteralPath $LockPath)) {
    [Console]::Error.WriteLine("bootstrap: missing lock file $LockPath")
    exit 1
}
$lock = Get-Content -LiteralPath $LockPath -Raw -Encoding UTF8 | ConvertFrom-Json
$lockSha256 = Get-Sha256 $LockPath

# --- discovery ---------------------------------------------------------------

function Get-JavaFacts([string]$javaHome) {
    $java = Join-Path $javaHome 'bin\java.exe'
    if (-not (Test-Path -LiteralPath $java)) { return $null }
    $r = Invoke-Native $java @('-version')
    if ($r.exit_code -ne 0) { return $null }
    $lines = @($r.text -split "`n" | Where-Object { $_.Trim() -ne '' })
    $m = [regex]::Match($r.text, 'version\s+"([^"]+)"')
    $version = $null
    if ($m.Success) { $version = $m.Groups[1].Value }
    $runtime = $null
    if ($lines.Count -ge 2) { $runtime = $lines[1].Trim() }
    return [ordered]@{ java_home = $javaHome; version = $version; runtime = $runtime }
}

function Find-JdkCandidates {
    $roots = New-Object System.Collections.ArrayList
    [void]$roots.Add([ordered]@{ origin = 'mobile/.local'; path = (Join-Path $LocalRoot $lock.jdk.directory) })
    if ($env:JAVA_HOME) { [void]$roots.Add([ordered]@{ origin = 'JAVA_HOME'; path = $env:JAVA_HOME }) }
    $onPath = Get-Command java.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($onPath) { [void]$roots.Add([ordered]@{ origin = 'PATH'; path = (Split-Path -Parent (Split-Path -Parent $onPath.Source)) }) }
    $installed = @(
        "$env:ProgramFiles\Eclipse Adoptium", "$env:ProgramFiles\Java", "$env:ProgramFiles\Microsoft",
        "$env:ProgramFiles\Android\Android Studio\jbr", "$env:ProgramFiles\Zulu", "$env:ProgramFiles\BellSoft",
        "$env:LOCALAPPDATA\Programs\Android Studio\jbr", "$env:USERPROFILE\.jdks"
    )
    foreach ($base in $installed) {
        if (-not (Test-Path -LiteralPath $base)) { continue }
        if (Test-Path -LiteralPath (Join-Path $base 'bin\java.exe')) { [void]$roots.Add([ordered]@{ origin = 'installed'; path = $base }) }
        Get-ChildItem -LiteralPath $base -Directory -ErrorAction SilentlyContinue | ForEach-Object {
            if (Test-Path -LiteralPath (Join-Path $_.FullName 'bin\java.exe')) {
                [void]$roots.Add([ordered]@{ origin = 'installed'; path = $_.FullName })
            }
        }
    }
    $seen = @{}
    $out = New-Object System.Collections.ArrayList
    foreach ($root in $roots) {
        if (-not $root.path) { continue }
        $facts = Get-JavaFacts $root.path
        if ($null -eq $facts) { continue }
        $key = $facts.java_home.ToLowerInvariant() + '|' + $facts.version
        if ($seen.ContainsKey($key)) { continue }
        $seen[$key] = $true
        $facts['origin'] = $root.origin
        $facts['matches_pinned_version'] = ($facts.version -eq $lock.jdk.version_string)
        [void]$out.Add($facts)
    }
    return $out.ToArray()
}

# Reads each installed package's own package.xml. Versions are never inferred
# from directory names or a cache.
function Get-SdkPackageFacts([string]$sdk) {
    $facts = @{}
    if (-not $sdk -or -not (Test-Path -LiteralPath $sdk)) { return $facts }
    $files = @(Get-ChildItem -LiteralPath $sdk -Recurse -Depth 4 -Filter 'package.xml' -File -ErrorAction SilentlyContinue)
    foreach ($f in $files) {
        $text = Get-Content -LiteralPath $f.FullName -Raw -Encoding UTF8
        $p = [regex]::Match($text, '<localPackage\s+path="([^"]+)"')
        if (-not $p.Success) { continue }
        $revParts = New-Object System.Collections.ArrayList
        foreach ($tag in @('major', 'minor', 'micro')) {
            $m = [regex]::Match($text, "<$tag>([^<]+)</$tag>")
            if ($m.Success) { [void]$revParts.Add($m.Groups[1].Value) }
        }
        $sha = [regex]::Match($text, '<checksum\s+type="sha1">([0-9a-f]+)</checksum>')
        $name = [regex]::Match($text, '<display-name>([^<]*)</display-name>')
        $facts[$p.Groups[1].Value] = [ordered]@{
            revision = ($revParts -join '.')
            archive_sha1 = $(if ($sha.Success) { $sha.Groups[1].Value } else { $null })
            display_name = $(if ($name.Success) { $name.Groups[1].Value } else { $null })
        }
    }
    return $facts
}

function Get-SdkLicenses([string]$sdk) {
    $accepted = @{}
    if (-not $sdk) { return $accepted }
    $dir = Join-Path $sdk 'licenses'
    if (Test-Path -LiteralPath $dir) {
        Get-ChildItem -LiteralPath $dir -File | ForEach-Object {
            $hashes = @(Get-Content -LiteralPath $_.FullName | Where-Object { $_ -match '^[0-9a-f]{40}' })
            $accepted[$_.Name] = $hashes.Count
        }
    }
    return $accepted
}

function Get-AdbDevices([string]$adb) {
    $devices = New-Object System.Collections.ArrayList
    if (-not $adb) { return @() }
    $r = Invoke-Native $adb @('devices', '-l')
    $listed = $false
    foreach ($line in ($r.text -split "`n")) {
        $line = $line.Trim()
        if ($line -like 'List of devices attached*') { $listed = $true; continue }
        if (-not $listed -or $line -eq '') { continue }
        $parts = $line -split '\s+'
        if ($parts.Count -lt 2) { continue }
        $model = $null
        foreach ($part in $parts) { if ($part -like 'model:*') { $model = $part.Substring(6) } }
        # Device serials are deliberately not read into the report.
        [void]$devices.Add([ordered]@{ state = $parts[1]; model = $model })
    }
    return $devices.ToArray()
}

function Get-UsbAndroidDevices {
    $out = New-Object System.Collections.ArrayList
    try {
        $entities = Get-CimInstance Win32_PnPEntity -ErrorAction Stop |
            Where-Object { $_.Name -match 'Android|ADB|Samsung|Galaxy|MTP' }
        foreach ($e in $entities) { [void]$out.Add([ordered]@{ name = $e.Name; class = $e.PNPClass; status = $e.Status }) }
    } catch { }
    return $out.ToArray()
}

function Get-VirtualizationFacts {
    $v = [ordered]@{}
    $v['hypervisor_present'] = $null
    try { $v['hypervisor_present'] = [bool](Get-CimInstance Win32_ComputerSystem -ErrorAction Stop).HypervisorPresent } catch { }
    $v['windows_hypervisor_platform_dll'] = Test-Path -LiteralPath (Join-Path $env:SystemRoot 'System32\WinHvPlatform.dll')
    $v['virtualization_based_security_status'] = $null
    try {
        $dg = Get-CimInstance -Namespace 'root\Microsoft\Windows\DeviceGuard' -ClassName Win32_DeviceGuard -ErrorAction Stop
        $v['virtualization_based_security_status'] = $dg.VirtualizationBasedSecurityStatus
    } catch { }
    $v['long_paths_enabled'] = $null
    try { $v['long_paths_enabled'] = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -ErrorAction Stop).LongPathsEnabled } catch { }
    $v['note'] = 'Heuristic host facts only. emulator -accel-check on an installed emulator is the definitive accelerator test.'
    return $v
}

# --- acquisition -------------------------------------------------------------

function Get-VerifiedDownload([string]$url, [string]$sha256, [string]$fileName, [string]$algorithm = 'SHA256') {
    $dest = Join-Path $DownloadRoot $fileName
    if ((Get-FileHashValue $dest $algorithm) -eq $sha256) { return $false }
    Ensure-Directory $DownloadRoot
    if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Force }   # an unverified or partial file
    $partial = $dest + '.part'
    Write-Host "bootstrap: downloading $url"
    Add-Type -AssemblyName System.Net.Http
    $attempts = 0
    $resumed = 0
    while ($true) {
        $attempts++
        $have = 0
        if (Test-Path -LiteralPath $partial) { $have = (Get-Item -LiteralPath $partial).Length }
        $handler = New-Object System.Net.Http.HttpClientHandler
        $client = New-Object System.Net.Http.HttpClient($handler)
        $client.Timeout = [TimeSpan]::FromMinutes(180)
        $client.DefaultRequestHeaders.UserAgent.ParseAdd('freshshuffle-bootstrap/1')
        $request = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::Get, $url)
        $response = $null
        try {
            if ($have -gt 0) {
                # Continue from the bytes already on disk instead of starting over.
                $request.Headers.Range = New-Object System.Net.Http.Headers.RangeHeaderValue($have, $null)
            }
            $response = $client.SendAsync($request, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
            $code = [int]$response.StatusCode
            if ($code -ne 200 -and $code -ne 206) { throw "download failed: HTTP $code $url" }
            $append = $have -gt 0 -and $code -eq 206
            if (-not $append) { $have = 0 }
            $total = $null
            if ($response.Content.Headers.ContentRange -and $response.Content.Headers.ContentRange.HasLength) {
                $total = [long]$response.Content.Headers.ContentRange.Length
            } elseif ($response.Content.Headers.ContentLength -and $code -eq 200) {
                $total = [long]$response.Content.Headers.ContentLength
            }
            $input = $response.Content.ReadAsStreamAsync().GetAwaiter().GetResult()
            $mode = [System.IO.FileMode]::Create
            if ($append) { $mode = [System.IO.FileMode]::Append }
            $output = New-Object System.IO.FileStream($partial, $mode)
            try { $input.CopyTo($output) } finally { $output.Dispose(); $input.Dispose() }
            $size = (Get-Item -LiteralPath $partial).Length
            if ($null -ne $total -and $size -ne $total) { throw "download incomplete: $size of $total bytes" }
        } catch {
            if ($attempts -ge 10) { throw }
            $resumed++
            Write-Host "bootstrap: interrupted ($($_.Exception.Message)); resuming attempt $attempts"
            Start-Sleep -Seconds (5 * $attempts)
            continue
        } finally {
            if ($response) { $response.Dispose() }
            $request.Dispose()
            $client.Dispose()
            $handler.Dispose()
        }
        $actual = Get-FileHashValue $partial $algorithm
        if ($actual -eq $sha256) {
            Move-Item -LiteralPath $partial -Destination $dest -Force
            if ($resumed -gt 0) { Write-Host "bootstrap: download completed after $resumed resumed attempt(s)" }
            return $true
        }
        # Wrong content, for example a server that ignored the range: start over.
        Remove-Item -LiteralPath $partial -Force
        if ($attempts -ge 3) { throw "checksum mismatch for $url : expected $sha256, got $actual" }
    }
}

# Reads the revision an unpacked SDK package declares in its source.properties.
function Get-UnpackedRevision([string]$directory) {
    $file = Join-Path $directory 'source.properties'
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { return $null }
    foreach ($line in Get-Content -LiteralPath $file) {
        if ($line -match '^Pkg\.Revision\s*=\s*(.+)$') { return $Matches[1].Trim() }
    }
    return $null
}

# Extracts a verified archive and returns its single top-level directory. The
# caller moves that directory and then removes the staging parent.
function Expand-VerifiedArchive([string]$zip) {
    Ensure-Directory $TempRoot
    $staging = Join-Path $TempRoot ([Guid]::NewGuid().ToString('N'))
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::ExtractToDirectory($zip, $staging)
    $top = @(Get-ChildItem -LiteralPath $staging -Directory)
    if ($top.Count -ne 1) {
        Remove-Item -LiteralPath $staging -Recurse -Force
        throw "archive $zip has $($top.Count) top-level directories; one was expected"
    }
    return [ordered]@{ staging = $staging; top = $top[0].FullName }
}

function Remove-Staging([string]$staging) {
    $resolved = [IO.Path]::GetFullPath($staging)
    $allowed = [IO.Path]::GetFullPath($TempRoot).TrimEnd('\') + '\'
    if (-not $resolved.StartsWith($allowed, [StringComparison]::OrdinalIgnoreCase)) { throw "refusing to remove $staging" }
    if (Test-Path -LiteralPath $resolved) { Remove-Item -LiteralPath $resolved -Recurse -Force }
}

# The wrapper keeps its distribution under <gradle home>/wrapper/dists/<name>/<hash>,
# where the hash is base36 of the MD5 of the distribution URL (Gradle's
# PathAssembler). Seeding that directory with the verified archive spares a
# second download of the same bytes; the wrapper still checks
# distributionSha256Sum before it extracts anything.
function Get-WrapperDistributionHash([string]$url) {
    Add-Type -AssemblyName System.Numerics
    $md5 = [System.Security.Cryptography.MD5]::Create()
    $bytes = $md5.ComputeHash([Text.Encoding]::UTF8.GetBytes($url))
    [Array]::Reverse($bytes)
    $unsigned = New-Object byte[] ($bytes.Length + 1)
    [Array]::Copy($bytes, 0, $unsigned, 0, $bytes.Length)
    $number = New-Object System.Numerics.BigInteger(,$unsigned)
    $thirtySix = New-Object System.Numerics.BigInteger 36
    $digits = '0123456789abcdefghijklmnopqrstuvwxyz'
    $text = ''
    while ($number.Sign -gt 0) {
        $text = $digits[[int]($number % $thirtySix)] + $text
        $number = [System.Numerics.BigInteger]::Divide($number, $thirtySix)
    }
    if ($text -eq '') { $text = '0' }
    return $text
}

function Seed-WrapperDistribution([string]$gradleHome, [string]$archive) {
    $name = 'gradle-' + $lock.gradle.version + '-bin'
    $directory = Join-Path $gradleHome ('wrapper\dists\' + $name + '\' + (Get-WrapperDistributionHash $lock.gradle.url))
    $zip = Join-Path $directory ($name + '.zip')
    if ((Test-Path -LiteralPath ($zip + '.ok')) -or (Test-Path -LiteralPath $zip)) { return $false }
    Ensure-Directory $directory
    Copy-Item -LiteralPath $archive -Destination $zip
    return $true
}

# --- report ------------------------------------------------------------------

$localJdk = Join-Path $LocalRoot $lock.jdk.directory
$localGradle = Join-Path $LocalRoot $lock.gradle.directory
$localSdk = Join-Path $LocalRoot 'android-sdk'
$wrapperJar = Join-Path $MobileRoot 'gradle\wrapper\gradle-wrapper.jar'
$wrapperProperties = Join-Path $MobileRoot 'gradle\wrapper\gradle-wrapper.properties'

$report = [ordered]@{
    schema = $Schema
    mode = ''
    generated_utc = Get-UtcNow
    repository_root = $RepoRoot
    local_root = $LocalRoot
    lock_version = $lock.lock_version
    lock_sha256 = $lockSha256
    host = [ordered]@{
        os = [Environment]::OSVersion.VersionString
        is_64_bit_os = [Environment]::Is64BitOperatingSystem
        powershell = $PSVersionTable.PSVersion.ToString()
        processor_count = [Environment]::ProcessorCount
    }
    jdk = [ordered]@{}
    gradle = [ordered]@{}
    android_sdk = [ordered]@{}
    adb = [ordered]@{}
    virtualization = Get-VirtualizationFacts
    prepared = (New-Object System.Collections.ArrayList)
    missing = (New-Object System.Collections.ArrayList)
    user_actions = (New-Object System.Collections.ArrayList)
    device_checks = 'pending'
}

function Test-Wrapper {
    if (-not (Test-Path -LiteralPath $wrapperJar) -or -not (Test-Path -LiteralPath $wrapperProperties)) { return $false }
    if ((Get-Sha256 $wrapperJar) -ne $lock.gradle.wrapper_jar_sha256) { return $false }
    if (-not (Test-Path -LiteralPath (Join-Path $MobileRoot 'gradlew')) -or -not (Test-Path -LiteralPath (Join-Path $MobileRoot 'gradlew.bat'))) { return $false }
    # The properties file escapes the colon in the URL (https\:); compare the unescaped form.
    $properties = (Get-Content -LiteralPath $wrapperProperties -Raw).Replace('\:', ':')
    return (($properties -match ('distributionSha256Sum=' + $lock.gradle.sha256)) -and ($properties -match [regex]::Escape($lock.gradle.url)))
}

# Fills the jdk, gradle, android_sdk and adb sections from what is on disk.
function Get-Inventory {
    $jdk = [ordered]@{
        pinned = [ordered]@{ name = $lock.jdk.name; version = $lock.jdk.version_string; directory = $localJdk }
        candidates = @(Find-JdkCandidates)
        verified_local = $false
    }
    $marker = Join-Path $localJdk '.freshshuffle-verified'
    if ((Get-Sha256 (Join-Path $localJdk 'bin\java.exe')) -and (Test-Path -LiteralPath $marker)) {
        $jdk['verified_local'] = ((Get-Content -LiteralPath $marker -Raw).Trim() -eq $lock.jdk.sha256)
    }
    $report['jdk'] = $jdk

    $gradleMarker = Join-Path $localGradle '.freshshuffle-verified'
    $gradle = [ordered]@{
        pinned = [ordered]@{ version = $lock.gradle.version; distribution_sha256 = $lock.gradle.sha256; wrapper_jar_sha256 = $lock.gradle.wrapper_jar_sha256 }
        wrapper_verified = (Test-Wrapper)
        local_distribution = [ordered]@{ directory = $localGradle; verified = $false }
    }
    if ((Test-Path -LiteralPath (Join-Path $localGradle 'bin\gradle.bat')) -and ((Get-Sha256 $gradleMarker) -ne $null)) {
        $gradle.local_distribution.verified = ((Get-Content -LiteralPath $gradleMarker -Raw).Trim() -eq $lock.gradle.sha256)
    }
    $report['gradle'] = $gradle

    $discovered = New-Object System.Collections.ArrayList
    foreach ($candidate in @($localSdk, $env:ANDROID_HOME, $env:ANDROID_SDK_ROOT, (Join-Path $env:LOCALAPPDATA 'Android\Sdk'))) {
        if ($candidate -and (Test-Path -LiteralPath $candidate) -and -not $discovered.Contains($candidate)) { [void]$discovered.Add($candidate) }
    }
    $facts = Get-SdkPackageFacts $localSdk
    $packages = [ordered]@{}
    $wanted = New-Object System.Collections.ArrayList
    [void]$wanted.Add([ordered]@{ id = 'cmdline-tools;latest'; revision = $null; archive_sha1 = $null })
    foreach ($p in $lock.android_sdk.packages) {
        [void]$wanted.Add([ordered]@{ id = $p.id; revision = $p.revision; archive_sha1 = $p.repository_sha1 })
    }
    foreach ($entry in $wanted) {
        if ($packages.Contains($entry.id)) { continue }
        $installed = $facts[$entry.id]
        $row = [ordered]@{ pinned_revision = $entry.revision; installed = ($null -ne $installed); revision = $null; archive_sha1 = $null; matches_pin = $false }
        if ($null -ne $installed) {
            $row['revision'] = $installed.revision
            $row['archive_sha1'] = $installed.archive_sha1
            $same = ($null -eq $entry.revision) -or ($installed.revision -eq $entry.revision)
            if ($entry.archive_sha1 -and $installed.archive_sha1) { $same = ($same -and ($installed.archive_sha1 -eq $entry.archive_sha1)) }
            $row['matches_pin'] = $same
        }
        $packages[$entry.id] = $row
    }
    # Optional packages are unpacked archives read through their source.properties.
    foreach ($p in $lock.android_sdk.optional_packages) {
        if ($packages.Contains($p.id)) { continue }
        $revision = Get-UnpackedRevision (Join-Path $localSdk ($p.directory.Replace('/', '\')))
        $packages[$p.id] = [ordered]@{
            pinned_revision = $p.revision; installed = ($null -ne $revision); revision = $revision
            archive_sha1 = $null; matches_pin = ($revision -eq $p.revision); optional = $true
        }
    }
    $licenses = Get-SdkLicenses $localSdk
    $licenseId = $lock.android_sdk.license.id
    $report['android_sdk'] = [ordered]@{
        local_root = $localSdk
        discovered_roots = @($discovered)
        packages = $packages
        licenses = [ordered]@{
            required = @($licenseId)
            accepted = $licenses
            accepted_required = ($licenses.Contains($licenseId) -and $licenses[$licenseId] -gt 0)
            terms = $lock.android_sdk.license.url
            note = $lock.android_sdk.license.acceptance
        }
    }

    $adb = $null
    $adbCandidates = @((Join-Path $localSdk 'platform-tools\adb.exe'))
    foreach ($root in $discovered) { $adbCandidates += (Join-Path $root 'platform-tools\adb.exe') }
    foreach ($candidate in $adbCandidates) {
        if (Test-Path -LiteralPath $candidate) { $adb = $candidate; break }
    }
    if (-not $adb) {
        $onPath = Get-Command adb.exe -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($onPath) { $adb = $onPath.Source }
    }
    $adbFacts = [ordered]@{ path = $adb; version = $null; devices = @(); usb_android_devices = @(Get-UsbAndroidDevices) }
    if ($adb) {
        $r = Invoke-Native $adb @('version')
        if ($r.exit_code -eq 0) { $adbFacts['version'] = (($r.text -split "`n") | Where-Object { $_ -match '^Version:' } | Select-Object -First 1) }
        $adbFacts['devices'] = @(Get-AdbDevices $adb)
    }
    $report['adb'] = $adbFacts
}

function Add-Missing([string]$item) {
    if (-not $report.missing.Contains($item)) { [void]$report.missing.Add($item) }
}

# Turns the inventory into the verdict. A missing device is a pending check,
# never a toolchain failure: scripted tests never select a phone automatically.
function Get-Verdict {
    if (-not $report.jdk.verified_local) { Add-Missing 'jdk: the pinned Temurin JDK is not verified under mobile/.local' }
    if (-not $report.gradle.wrapper_verified) { Add-Missing 'gradle: the committed 9.5.0 wrapper is missing or not verified' }
    $wanted = @('cmdline-tools;latest') + @($lock.android_sdk.packages | ForEach-Object { $_.id })
    foreach ($id in $wanted) {
        $row = $report.android_sdk.packages[$id]
        if (-not $row.installed) { Add-Missing "android_sdk: package $id is not installed" }
        elseif (-not $row.matches_pin) { Add-Missing "android_sdk: package $id does not match the pinned revision or archive" }
    }
    if ($script:RequireEmulator) {
        foreach ($p in $lock.android_sdk.optional_packages) {
            $row = $report.android_sdk.packages[$p.id]
            if (-not $row.installed) { Add-Missing "android_sdk: optional package $($p.id) is not installed" }
            elseif (-not $row.matches_pin) { Add-Missing "android_sdk: optional package $($p.id) does not match the pinned revision" }
        }
    }
    if (-not $report.android_sdk.licenses.accepted_required) {
        Add-Missing "android_sdk: license $($lock.android_sdk.license.id) is not accepted"
        if (-not $report.user_actions.Contains('accept_android_sdk_license')) { [void]$report.user_actions.Add('accept_android_sdk_license') }
    }
    $attached = @(@($report.adb.devices) | Where-Object { $_.state -eq 'device' })
    $unauthorized = @(@($report.adb.devices) | Where-Object { $_.state -eq 'unauthorized' })
    if ($attached.Count -gt 0) { $report['device_checks'] = 'device_present_not_selected' }
    elseif ($unauthorized.Count -gt 0) { $report['device_checks'] = 'pending_device_unauthorized' }
    else { $report['device_checks'] = 'pending_no_device' }
}

function Resolve-ReportPath([string]$candidate) {
    $full = [IO.Path]::GetFullPath($candidate)
    foreach ($root in @($ReportRoot, [IO.Path]::GetTempPath())) {
        $rootFull = [IO.Path]::GetFullPath($root).TrimEnd('\') + '\'
        if ($full.StartsWith($rootFull, [StringComparison]::OrdinalIgnoreCase)) { return $full }
    }
    throw "-Out must be under $ReportRoot or the system temp directory; $candidate is neither"
}

function Write-Report {
    $report['verdict'] = [ordered]@{
        ready = ($report.missing.Count -eq 0)
        missing = @($report.missing)
        user_actions = @($report.user_actions)
        device_checks = $report.device_checks
    }
    $json = $report | ConvertTo-Json -Depth 12
    if ($Out -ne '') {
        $path = Resolve-ReportPath $Out
        Ensure-Directory (Split-Path -Parent $path)
        [IO.File]::WriteAllText($path, $json + "`n", (New-Object Text.UTF8Encoding($false)))
    }
    Write-Output "bootstrap: mode=$($report.mode) ready=$($report.verdict.ready) device_checks=$($report.device_checks)"
    foreach ($item in $report.prepared) { Write-Output "bootstrap: prepared: $item" }
    foreach ($item in $report.missing) { Write-Output "bootstrap: missing: $item" }
    foreach ($item in $report.user_actions) { Write-Output "bootstrap: user action: $item" }
    Write-Output $json
}

# --- main --------------------------------------------------------------------

$exitCode = 1
try {
    if ($CheckOnly -and $Prepare) { throw 'pass either -CheckOnly or -Prepare, not both' }
    if (-not $CheckOnly -and -not $Prepare) { $CheckOnly = $true }
    if ($Prepare) { $report['mode'] = 'Prepare' } else { $report['mode'] = 'CheckOnly' }
    Get-Inventory
    Get-Verdict

    if ($Prepare) {
        $licenseId = $lock.android_sdk.license.id
        $licenseAccepted = ($report.android_sdk.licenses.accepted_required -or $AcceptAndroidSdkLicense.IsPresent)

        # 1. JDK: a verified archive, extracted once under mobile/.local.
        if (-not $report.jdk.verified_local) {
            $archive = Join-Path $DownloadRoot $lock.jdk.file
            [void](Get-VerifiedDownload $lock.jdk.url $lock.jdk.sha256 $lock.jdk.file)
            $extracted = Expand-VerifiedArchive $archive
            if (Test-Path -LiteralPath $localJdk) { Remove-Item -LiteralPath $localJdk -Recurse -Force }
            Move-Item -LiteralPath $extracted.top -Destination $localJdk
            Remove-Staging $extracted.staging
            $facts = Get-JavaFacts $localJdk
            if ($null -eq $facts -or $facts.version -ne $lock.jdk.version_string) { throw "the extracted JDK does not report version $($lock.jdk.version_string)" }
            [IO.File]::WriteAllText((Join-Path $localJdk '.freshshuffle-verified'), $lock.jdk.sha256)
            [void]$report.prepared.Add("jdk $($facts.version) from $($lock.jdk.file)")
        }

        # 2. Gradle distribution, used only to generate the committed wrapper.
        $gradleMarker = Join-Path $localGradle '.freshshuffle-verified'
        $gradleFile = Split-Path -Leaf $lock.gradle.url
        if (-not (Test-Path -LiteralPath (Join-Path $localGradle 'bin\gradle.bat')) -or ((Get-Sha256 $gradleMarker) -eq $null)) {
            $archive = Join-Path $DownloadRoot $gradleFile
            [void](Get-VerifiedDownload $lock.gradle.url $lock.gradle.sha256 $gradleFile)
            $extracted = Expand-VerifiedArchive $archive
            if (Test-Path -LiteralPath $localGradle) { Remove-Item -LiteralPath $localGradle -Recurse -Force }
            Move-Item -LiteralPath $extracted.top -Destination $localGradle
            Remove-Staging $extracted.staging
            [IO.File]::WriteAllText($gradleMarker, $lock.gradle.sha256)
            [void]$report.prepared.Add("gradle $($lock.gradle.version) distribution")
        }

        # 3. Wrapper: generated by the verified distribution in an empty staging
        #    project, checked against Gradle's published wrapper checksum, then
        #    copied into mobile/.
        if (-not (Test-Wrapper)) {
            Ensure-Directory $TempRoot
            $staging = Join-Path $TempRoot ([Guid]::NewGuid().ToString('N'))
            Ensure-Directory $staging
            [IO.File]::WriteAllText((Join-Path $staging 'settings.gradle.kts'), "rootProject.name = `"wrapper`"`n")
            $gradleHome = Join-Path $LocalRoot 'gradle-home'
            $r = Invoke-Native (Join-Path $localGradle 'bin\gradle.bat') @(
                'wrapper', '--gradle-version', $lock.gradle.version, '--distribution-type', $lock.gradle.distribution,
                '--no-daemon', '--quiet', '-p', $staging
            ) @{ JAVA_HOME = $localJdk; GRADLE_USER_HOME = $gradleHome }
            if ($r.exit_code -ne 0) { Remove-Staging $staging; throw "wrapper generation failed ($($r.exit_code)): $($r.text)" }
            $generated = Join-Path $staging 'gradle\wrapper\gradle-wrapper.jar'
            $generatedSha = Get-Sha256 $generated
            if ($generatedSha -ne $lock.gradle.wrapper_jar_sha256) {
                Remove-Staging $staging
                throw "the generated wrapper jar sha256 $generatedSha does not match the published $($lock.gradle.wrapper_jar_sha256)"
            }
            Ensure-Directory (Join-Path $MobileRoot 'gradle\wrapper')
            foreach ($relative in @('gradlew', 'gradlew.bat', 'gradle\wrapper\gradle-wrapper.jar')) {
                Copy-Item -LiteralPath (Join-Path $staging $relative) -Destination (Join-Path $MobileRoot $relative) -Force
            }
            $properties = Get-Content -LiteralPath (Join-Path $staging 'gradle\wrapper\gradle-wrapper.properties') -Raw
            $properties = $properties.Replace("`r`n", "`n").TrimEnd() + "`ndistributionSha256Sum=" + $lock.gradle.sha256 + "`n"
            [IO.File]::WriteAllText($wrapperProperties, $properties, (New-Object Text.UTF8Encoding($false)))
            Remove-Staging $staging
            if (-not (Test-Wrapper)) { throw 'the copied wrapper does not verify against the lock' }
            [void]$report.prepared.Add('gradle wrapper 9.5.0')
        }
        if (Test-Path -LiteralPath (Join-Path $DownloadRoot $gradleFile)) {
            if (Seed-WrapperDistribution (Join-Path $LocalRoot 'gradle-home') (Join-Path $DownloadRoot $gradleFile)) {
                [void]$report.prepared.Add('wrapper distribution seeded from the verified archive')
            }
        }

        # 4. Android SDK. Nothing is downloaded until the user has accepted the
        #    SDK license; this script never answers for them.
        if (-not $licenseAccepted) {
            Get-Inventory
            Get-Verdict
            Write-Report
            [Console]::Error.WriteLine('bootstrap: user action required: accept the Android SDK License Agreement at ' + $lock.android_sdk.license.url)
            exit 3
        }
        $tools = $lock.android_sdk.command_line_tools
        $toolsRelative = $tools.install_directory.Replace('/', '\')
        $sdkmanager = Join-Path $localSdk ($toolsRelative + '\bin\sdkmanager.bat')
        if (-not (Test-Path -LiteralPath $sdkmanager)) {
            $archive = Join-Path $DownloadRoot $tools.file
            [void](Get-VerifiedDownload $tools.url $tools.sha256 $tools.file)
            $extracted = Expand-VerifiedArchive $archive
            Ensure-Directory $localSdk
            $target = Join-Path $localSdk $toolsRelative
            if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Recurse -Force }
            Ensure-Directory (Split-Path -Parent $target)
            Move-Item -LiteralPath $extracted.top -Destination $target
            Remove-Staging $extracted.staging
            [void]$report.prepared.Add("command-line tools $($tools.package) from $($tools.file)")
        }
        $sdkArguments = @("--sdk_root=$localSdk") + @($lock.android_sdk.packages | ForEach-Object { $_.id })
        $answers = "y`n" * 20
        $r = Invoke-Native $sdkmanager $sdkArguments @{ JAVA_HOME = $localJdk } $answers
        if ($r.exit_code -ne 0) { throw "sdkmanager failed ($($r.exit_code)): $($r.text)" }
        $r = Invoke-Native $sdkmanager @("--sdk_root=$localSdk", '--licenses') @{ JAVA_HOME = $localJdk } $answers
        if ($r.exit_code -ne 0) { throw "sdkmanager --licenses failed ($($r.exit_code)): $($r.text)" }
        [void]$report.prepared.Add('Android SDK packages ' + (@($lock.android_sdk.packages | ForEach-Object { $_.id }) -join ', '))

        # 5. Optional: the headless emulator and its Android 17 image, only when
        #    asked for. They come through the same resumable verified download
        #    (Google's index checksums are SHA-1) and are unpacked where the SDK
        #    tools expect them. An emulator is not proof of phone audio.
        if ($WithEmulator) {
            foreach ($p in $lock.android_sdk.optional_packages) {
                $target = Join-Path $localSdk ($p.directory.Replace('/', '\'))
                if ((Get-UnpackedRevision $target) -eq $p.revision) { continue }
                $archive = Join-Path $DownloadRoot $p.archive
                [void](Get-VerifiedDownload $p.url $p.repository_sha1 $p.archive 'SHA1')
                $extracted = Expand-VerifiedArchive $archive
                Ensure-Directory (Split-Path -Parent $target)
                if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Recurse -Force }
                Move-Item -LiteralPath $extracted.top -Destination $target
                Remove-Staging $extracted.staging
                if ((Get-UnpackedRevision $target) -ne $p.revision) { throw "the unpacked $($p.id) does not report revision $($p.revision)" }
                [void]$report.prepared.Add("optional package $($p.id) revision $($p.revision)")
            }
        }

        Ensure-Directory $LocalRoot
        $basis = 'already recorded in the SDK licenses directory'
        if ($AcceptAndroidSdkLicense.IsPresent) { $basis = 'operator attestation on the command line' }
        $envRecord = [ordered]@{
            schema = 'toolchain-env/1'
            prepared_utc = Get-UtcNow
            lock_sha256 = $lockSha256
            java_home = $localJdk
            gradle_user_home = (Join-Path $LocalRoot 'gradle-home')
            android_sdk_root = $localSdk
            android_sdk_license = [ordered]@{ id = $licenseId; accepted = $true; basis = $basis }
            emulator = [ordered]@{
                path = (Join-Path $localSdk 'emulator\emulator.exe')
                system_image = 'system-images;android-37.0;default;x86_64'
                note = 'Headless checks only. An emulator is not proof of phone audio.'
            }
        }
        [IO.File]::WriteAllText($EnvPath, (($envRecord | ConvertTo-Json -Depth 6) + "`n"), (New-Object Text.UTF8Encoding($false)))
        Get-Inventory
        Get-Verdict
    }

    Write-Report
    if ($report.verdict.ready) { $exitCode = 0 } else { $exitCode = 2 }
} catch {
    [Console]::Error.WriteLine('bootstrap: ' + $_.Exception.Message)
    try {
        Get-Inventory
        $report['error'] = $_.Exception.Message
        Write-Report
    } catch { }
    $exitCode = 1
}
exit $exitCode
