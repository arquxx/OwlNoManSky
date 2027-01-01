#requires -Version 5.1
<#
.SYNOPSIS
    OwlNoManSky Vulkan Crash Guard diagnostic & safe remediation engine.
.DESCRIPTION
    Self-contained PowerShell backend for diagnosing and safely fixing No Man's Sky
    (NMS.exe) Vulkan crashes, overlay conflicts, Dozen/dzn Vulkan-on-D3D12 misrouting,
    corrupt TKGRAPHICSSETTINGS.MXML / GCMODSETTINGS.MXML, legacy PCBANKS/MODS layout,
    and GPU driver/TDR issues. Emits JSON envelope schemaVersion "1.0.0".
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)]
    [ValidateSet('Scan', 'KillOverlays', 'QuarantineProxies', 'QuarantineMods', 'EnableWerDumps', 'RestoreAll', 'ResetGraphicsSettings', 'ExportReport', 'WatchStream')]
    [string]$Action = 'Scan',

    [string]$GamePath = '',
    [string]$RollbackStatePath = '',
    [string]$OutputPath = '',
    [ValidateSet('All', 'BisectHalf', 'KeepSingle')]
    [string]$ModMode = 'All',
    [string]$TargetMod = '',
    [int]$WatchTimeoutSeconds = 300,
    [switch]$DryRun,
    [switch]$Json
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$script:AuditTrace = New-Object System.Collections.Generic.List[object]
function Add-Trace([string]$Step, [string]$Status, [string]$Detail) {
    $script:AuditTrace.Add([ordered]@{
        ts     = (Get-Date).ToString('HH:mm:ss')
        step   = $Step
        status = $Status
        detail = $Detail
    }) | Out-Null
}

function Get-RollbackPath {
    if ($RollbackStatePath -and $RollbackStatePath.Trim().Length -gt 0) {
        return $RollbackStatePath.Trim()
    }
    $localApp = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { [Environment]::GetFolderPath('LocalApplicationData') }
    return (Join-Path (Join-Path (Join-Path $localApp 'OwlNoManSky') 'crash_guard') 'rollback_state.json')
}

function Read-RollbackState {
    $p = Get-RollbackPath
    if (Test-Path -LiteralPath $p) {
        try {
            $raw = Get-Content -LiteralPath $p -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($raw) { return $raw }
        } catch {}
    }
    return [pscustomobject]@{
        quarantinedProxies = @()
        quarantinedMods    = @()
        werEnabledBefore   = $false
        werChanged         = $false
    }
}

function Save-RollbackState($State) {
    $p = Get-RollbackPath
    $dir = Split-Path -Parent $p
    if (-not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($p, ($State | ConvertTo-Json -Depth 6), $utf8NoBom)
}

function Test-IsAdmin {
    try {
        $id = [Security.Principal.WindowsIdentity]::GetCurrent()
        $pr = New-Object Security.Principal.WindowsPrincipal($id)
        return $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    } catch { return $false }
}

function Get-OverlayCatalog {
    return @(
        @{ Proc = 'RTSS';             Name = 'RivaTuner Statistics Server'; Risk = 'HIGH'; Note = 'Hooks Vulkan swapchain & causes startup crashes.' },
        @{ Proc = 'MSIAfterburner';   Name = 'MSI Afterburner';             Risk = 'HIGH'; Note = 'Hosts RTSS overlay injection.' },
        @{ Proc = 'Overwolf';         Name = 'Overwolf';                    Risk = 'HIGH'; Note = 'Known Vulkan overlay conflict.' },
        @{ Proc = 'Medal';            Name = 'Medal Recorder';              Risk = 'HIGH'; Note = 'Injects Vulkan capture layer.' },
        @{ Proc = 'AMDRSServ';        Name = 'AMD Radeon Settings Service'; Risk = 'MEDIUM'; Note = 'AMD overlay/capture hook.' },
        @{ Proc = 'RadeonSoftware';   Name = 'AMD Adrenalin Overlay';       Risk = 'MEDIUM'; Note = 'AMD overlay hook.' },
        @{ Proc = 'Discord';          Name = 'Discord Overlay';             Risk = 'MEDIUM'; Note = 'Disable in-game overlay if crashing.' },
        @{ Proc = 'GameBar';          Name = 'Xbox Game Bar';               Risk = 'MEDIUM'; Note = 'Background capture overlay.' },
        @{ Proc = 'NVIDIA Overlay';   Name = 'NVIDIA App Overlay';          Risk = 'MEDIUM'; Note = 'ShadowPlay Vulkan layer.' },
        @{ Proc = 'nvcontainer';      Name = 'NVIDIA Container';            Risk = 'LOW';    Note = 'Protected driver host (not terminated).' }
    )
}

function Get-ProtectedProcs {
    return @('steam', 'steamwebhelper', 'GalaxyClient', 'XboxApp', 'nvcontainer', 'explorer', 'svchost', 'NMS')
}

function Scan-Overlays {
    $hits = @()
    $catalog = Get-OverlayCatalog
    $protected = Get-ProtectedProcs
    foreach ($item in $catalog) {
        $procs = @(Get-Process -Name $item.Proc -ErrorAction SilentlyContinue)
        foreach ($p in $procs) {
            $isProt = $protected -contains $p.ProcessName
            $hits += [ordered]@{
                processName = $p.ProcessName
                pid         = $p.Id
                displayName = $item.Name
                risk        = $item.Risk
                note        = $item.Note
                protected   = $isProt
            }
        }
    }
    return $hits
}

function Scan-Events {
    $ev1000 = @()
    $ev1001 = 0
    $ev4101 = 0
    $since = (Get-Date).AddDays(-14)
    try {
        $raw1000 = @(Get-WinEvent -FilterHashtable @{ LogName = 'Application'; Id = 1000; StartTime = $since } -MaxEvents 40 -ErrorAction SilentlyContinue)
        foreach ($ev in $raw1000) {
            $msg = [string]$ev.Message
            if ($msg -match 'NMS\.exe') {
                $faultMod = ''
                $excCode = ''
                if ($msg -match 'Faulting module name:\s*([^\r\n,]+)') { $faultMod = $Matches[1].Trim() }
                if ($msg -match 'Exception code:\s*(0x[0-9a-fA-F]+)') { $excCode = $Matches[1].Trim() }
                $ev1000 += [ordered]@{
                    time           = $ev.TimeCreated.ToString('yyyy-MM-dd HH:mm:ss')
                    faultingModule = $faultMod
                    exceptionCode  = $excCode
                    summary        = ($msg -split "`r?`n")[0..2] -join ' '
                }
            }
        }
    } catch { Add-Trace 'Events1000' 'WARN' $_.Exception.Message }

    try {
        $ev1001 = @(Get-WinEvent -FilterHashtable @{ LogName = 'Application'; Id = 1001; StartTime = $since } -MaxEvents 60 -ErrorAction SilentlyContinue | Where-Object { $_.Message -match 'NMS\.exe' }).Count
    } catch {}
    try {
        $ev4101 = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 4101; StartTime = $since } -MaxEvents 30 -ErrorAction SilentlyContinue).Count
    } catch {}

    return [ordered]@{
        appCrashes1000 = @($ev1000)
        werReports1001 = $ev1001
        gpuTdr4101     = $ev4101
    }
}

function Scan-Dumps {
    $dumps = @()
    $dirs = @()
    if ($env:TEMP) { $dirs += $env:TEMP }
    if ($env:LOCALAPPDATA) {
        $dirs += (Join-Path $env:LOCALAPPDATA 'Temp')
        $dirs += (Join-Path $env:LOCALAPPDATA 'CrashDumps')
    }
    $seen = @{}
    foreach ($d in $dirs) {
        if (-not (Test-Path -LiteralPath $d)) { continue }
        $files = @(Get-ChildItem -LiteralPath $d -Filter '*.dmp' -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'NMS' } | Sort-Object LastWriteTime -Descending | Select-Object -First 15)
        foreach ($f in $files) {
            if ($seen.ContainsKey($f.FullName)) { continue }
            $seen[$f.FullName] = $true
            $faultModule = ''
            if ($f.Name -match 'NMS_crash_[^_]+_([^_@]+@0x[0-9A-Fa-f]+)') {
                $faultModule = $matches[1]
            }
            $dumps += [ordered]@{
                name        = $f.Name
                path        = $f.FullName
                sizeBytes   = $f.Length
                modified    = $f.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss')
                faultModule = $faultModule
            }
        }
    }
    return $dumps
}

function Scan-GameAudit([string]$Root) {
    $audit = [ordered]@{
        gameDir              = $Root
        validGameDir         = $false
        binariesProxies      = @()
        activeModsCount      = 0
        legacyPaksCount      = 0
        hasDisableModsTxt    = $false
        disableAllModsFlag   = $false
        graphicsXmlValid      = $false
        graphicsXmlError      = ''
        modSettingsXmlValid   = $false
        nozavolochenInstalled = $false
        nozavolochenLogTail   = @()
        fullLogTail           = @()
        vulkanDozenConflict   = $false
        vulkanOutOfMemory     = $false
        vulkanDeviceLost      = $false
    }
    if (-not $Root -or -not (Test-Path -LiteralPath $Root)) { return $audit }
    $audit.validGameDir = (Test-Path -LiteralPath (Join-Path $Root 'Binaries\NMS.exe')) -or (Test-Path -LiteralPath (Join-Path $Root 'GAMEDATA'))

    $binDir = Join-Path $Root 'Binaries'
    if (Test-Path -LiteralPath $binDir) {
        $proxyNames = @('dxgi.dll', 'd3d11.dll', 'd3d12.dll', 'reshade64.dll', 'reshade.ini')
        foreach ($pn in $proxyNames) {
            $fp = Join-Path $binDir $pn
            if (Test-Path -LiteralPath $fp) {
                $item = Get-Item -LiteralPath $fp
                $audit.binariesProxies += [ordered]@{
                    name      = $item.Name
                    path      = $item.FullName
                    sizeBytes = $item.Length
                }
            }
        }
        $audit.nozavolochenInstalled = Test-Path -LiteralPath (Join-Path $binDir 'xinput9_1_0.dll')
        $nLogPath = Join-Path $binDir 'nozavolochen.log'
        if (Test-Path -LiteralPath $nLogPath) {
            $audit.nozavolochenLogTail = @(Get-Content -LiteralPath $nLogPath -Tail 40 -ErrorAction SilentlyContinue)
        }
        $logPath = Join-Path $binDir 'FullLog.txt'
        if (Test-Path -LiteralPath $logPath) {
            $tail = @(Get-Content -LiteralPath $logPath -Tail 60 -ErrorAction SilentlyContinue)
            $audit.fullLogTail = $tail
            $joined = $tail -join "`n"
            if ($joined -match 'dzn_device\.c|Dozen') { $audit.vulkanDozenConflict = $true }
            if ($joined -match 'VK_ERROR_OUT_OF_DEVICE_MEMORY') { $audit.vulkanOutOfMemory = $true }
            if ($joined -match 'VK_ERROR_DEVICE_LOST') { $audit.vulkanDeviceLost = $true }
        }
    }

    $modsDir = Join-Path $Root 'GAMEDATA\MODS'
    if (Test-Path -LiteralPath $modsDir) {
        $audit.activeModsCount = @(Get-ChildItem -LiteralPath $modsDir -ErrorAction SilentlyContinue | Where-Object { $_.Name -notlike '_OwlNoManSky*' -and $_.Name -notlike '.*' }).Count
    }
    $legacyDir = Join-Path $Root 'GAMEDATA\PCBANKS\MODS'
    if (Test-Path -LiteralPath $legacyDir) {
        $audit.legacyPaksCount = @(Get-ChildItem -LiteralPath $legacyDir -Filter '*.pak' -ErrorAction SilentlyContinue).Count
    }
    $audit.hasDisableModsTxt = Test-Path -LiteralPath (Join-Path $Root 'GAMEDATA\PCBANKS\DISABLEMODS.TXT')

    $gfxPath = Join-Path $Root 'Binaries\SETTINGS\TKGRAPHICSSETTINGS.MXML'
    if (Test-Path -LiteralPath $gfxPath) {
        try {
            [xml]$null = Get-Content -LiteralPath $gfxPath -Raw -Encoding UTF8
            $audit.graphicsXmlValid = $true
        } catch {
            $audit.graphicsXmlError = $_.Exception.Message
        }
    }

    $msPath = Join-Path $Root 'Binaries\SETTINGS\GCMODSETTINGS.MXML'
    if (Test-Path -LiteralPath $msPath) {
        try {
            [xml]$doc = Get-Content -LiteralPath $msPath -Raw -Encoding UTF8
            $audit.modSettingsXmlValid = $true
            $node = $doc.SelectSingleNode("//Property[@name='DisableAllMods']")
            if ($node -and ($node.GetAttribute('value') -eq 'true')) {
                $audit.disableAllModsFlag = $true
            }
        } catch {}
    }

    return $audit
}

function Get-WerDumpStatus {
    $regPath = 'HKLM:\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps\NMS.exe'
    return (Test-Path -LiteralPath $regPath)
}

function Build-Verdict($Overlays, $Events, $Dumps, $Audit) {
    $severity = 'INFO'
    $headline = 'No active Vulkan crash triggers detected.'
    $explanation = 'No recent NMS.exe crashes, Dozen/dzn conflicts, or corrupt settings files were found.'
    $evidence = @()
    $actions = @()

    if ($Audit.vulkanDozenConflict) {
        $severity = 'CRITICAL'
        $headline = 'Microsoft Dozen (dzn_device.c) Vulkan-on-D3D12 layer conflict detected.'
        $explanation = 'NMS.exe hit a Mesa/Dozen compatibility layer instead of your real GPU Vulkan driver. Update GPU drivers cleanly or remove conflicting Vulkan SDK/wrapper layers.'
        $evidence += 'FullLog.txt references dzn_device.c / Dozen.'
    } elseif ($Audit.vulkanOutOfMemory) {
        $severity = 'CRITICAL'
        $headline = 'Vulkan out-of-device-memory crash (VK_ERROR_OUT_OF_DEVICE_MEMORY).'
        $explanation = 'GPU VRAM was exhausted or intercepted by an invalid Vulkan driver/layer. Clear shader caches, close overlays, and lower TextureDetail/ResolutionScale.'
        $evidence += 'FullLog.txt contains VK_ERROR_OUT_OF_DEVICE_MEMORY.'
    } elseif ($Audit.vulkanDeviceLost) {
        $severity = 'HIGH'
        $headline = 'Vulkan GPU device lost (VK_ERROR_DEVICE_LOST).'
        $explanation = 'The GPU driver reset while running NMS.exe. Often caused by overlays, unstable OC, or TDR timeouts.'
        $evidence += 'FullLog.txt contains VK_ERROR_DEVICE_LOST.'
    }

    if ($Audit.graphicsXmlError) {
        $severity = 'CRITICAL'
        $headline = 'TKGRAPHICSSETTINGS.MXML is corrupted.'
        $explanation = 'Invalid XML in TKGRAPHICSSETTINGS.MXML can prevent NMS.exe from launching. Back it up and let the game regenerate a clean copy.'
        $evidence += "XML Error: $($Audit.graphicsXmlError)"
        $actions += [ordered]@{ actionId = 'ResetGraphicsSettings'; label = 'Reset TKGRAPHICSSETTINGS.MXML'; reason = 'Moves corrupt XML to backup so NMS regenerates defaults.' }
    }

    if ($Audit.binariesProxies.Count -gt 0) {
        if ($severity -eq 'INFO') { $severity = 'HIGH'; $headline = 'Third-party graphics proxy / ReShade files found in Binaries/.' }
        $evidence += "Binaries proxies: $(($Audit.binariesProxies | ForEach-Object { $_.name }) -join ', ')"
        $actions += [ordered]@{ actionId = 'QuarantineProxies'; label = 'Quarantine Binaries/ Proxies'; reason = 'Reversibly moves dxgi.dll / ReShade files out of Binaries/.' }
    }

    $killable = @($Overlays | Where-Object { -not $_.protected -and $_.risk -ne 'LOW' })
    if ($killable.Count -gt 0) {
        if ($severity -eq 'INFO') { $severity = 'HIGH'; $headline = 'Conflicting overlay software is currently running.' }
        $evidence += "Running overlays: $(($killable | ForEach-Object { $_.displayName } | Select-Object -Unique) -join ', ')"
        $actions += [ordered]@{ actionId = 'KillOverlays'; label = 'Close Conflicting Overlays'; reason = 'Stops RTSS/Afterburner/Discord/Overwolf/AMD overlay processes safely.' }
    }

    if ($Audit.disableAllModsFlag) {
        $evidence += 'GCMODSETTINGS.MXML currently has DisableAllMods=true (mods paused).'
    }
    if ($Audit.legacyPaksCount -gt 0 -or $Audit.hasDisableModsTxt) {
        $evidence += "Legacy PCBANKS layout detected (legacy .pak: $($Audit.legacyPaksCount), DISABLEMODS.TXT: $($Audit.hasDisableModsTxt))."
    }
    if ($Events.appCrashes1000.Count -gt 0) {
        if ($severity -eq 'INFO') { $severity = 'HIGH'; $headline = "$($Events.appCrashes1000.Count) recent NMS.exe crash event(s) found." }
        $evidence += "Event ID 1000 crashes (14d): $($Events.appCrashes1000.Count)"
    }
    if ($Events.gpuTdr4101 -gt 0) {
        $evidence += "GPU TDR resets (Event 4101, 14d): $($Events.gpuTdr4101)"
    }
    if ($Dumps.Count -gt 0) {
        $evidence += "Found $($Dumps.Count) NMS crash dump file(s)."
    }

    if ($Audit.activeModsCount -gt 0 -and $Events.appCrashes1000.Count -gt 0) {
        $actions += [ordered]@{ actionId = 'QuarantineMods'; label = 'Isolate Half of Mods (Bisect)'; reason = 'Reversibly isolates half of GAMEDATA/MODS to find crashing mods.' }
    }

    return [ordered]@{
        severity           = $severity
        headline           = $headline
        explanation        = $explanation
        evidence           = @($evidence)
        recommendedActions = @($actions)
    }
}

function Invoke-Scan {
    Add-Trace 'Scan' 'INFO' "Scanning game path: $GamePath"
    $overlays = @(Scan-Overlays)
    $events   = Scan-Events
    $dumps    = @(Scan-Dumps)
    $audit    = Scan-GameAudit $GamePath
    $verdict  = Build-Verdict $overlays $events $dumps $audit
    $rb       = Read-RollbackState
    return [ordered]@{
        gameDir       = $GamePath
        isAdmin       = Test-IsAdmin
        werEnabled    = Get-WerDumpStatus
        overlays      = @($overlays)
        events        = $events
        dumps         = @($dumps)
        audit         = $audit
        verdict       = $verdict
        rollbackState = $rb
    }
}

function Invoke-KillOverlays {
    $overlays = @(Scan-Overlays | Where-Object { -not $_.protected -and $_.risk -ne 'LOW' })
    $planned = @()
    foreach ($ov in $overlays) {
        $planned += "Stop process $($ov.processName) (PID $($ov.pid) - $($ov.displayName))"
        if (-not $DryRun) {
            try {
                Stop-Process -Id $ov.pid -Force -ErrorAction Stop
                Add-Trace 'KillOverlays' 'OK' "Stopped $($ov.processName) ($($ov.pid))"
            } catch {
                Add-Trace 'KillOverlays' 'WARN' "Could not stop $($ov.processName): $($_.Exception.Message)"
            }
        }
    }
    return [ordered]@{ dryRun = [bool]$DryRun; planned = $planned; count = $planned.Count }
}

function Invoke-QuarantineProxies {
    $binDir = Join-Path $GamePath 'Binaries'
    $qDir = Join-Path $binDir '_OwlNoManSky_Quarantine'
    $proxyNames = @('dxgi.dll', 'd3d11.dll', 'd3d12.dll', 'reshade64.dll', 'reshade.ini')
    $rb = Read-RollbackState
    $moved = @($rb.quarantinedProxies)
    $planned = @()
    foreach ($pn in $proxyNames) {
        $fp = Join-Path $binDir $pn
        if (Test-Path -LiteralPath $fp) {
            $dst = Join-Path $qDir $pn
            $planned += "Move $fp -> $dst"
            if (-not $DryRun) {
                if (-not (Test-Path -LiteralPath $qDir)) { New-Item -ItemType Directory -Path $qDir -Force | Out-Null }
                Move-Item -LiteralPath $fp -Destination $dst -Force
                $moved += [ordered]@{ src = $fp; dst = $dst }
                Add-Trace 'QuarantineProxies' 'OK' "Quarantined $pn"
            }
        }
    }
    if (-not $DryRun) {
        $rb.quarantinedProxies = $moved
        Save-RollbackState $rb
    }
    return [ordered]@{ dryRun = [bool]$DryRun; planned = $planned; count = $planned.Count }
}

function Invoke-QuarantineMods {
    $modsDir = Join-Path $GamePath 'GAMEDATA\MODS'
    $qDir = Join-Path $GamePath 'GAMEDATA\_OwlNoManSky_ModQuarantine'
    if (-not (Test-Path -LiteralPath $modsDir)) {
        return [ordered]@{ dryRun = [bool]$DryRun; planned = @(); count = 0 }
    }
    $items = @(Get-ChildItem -LiteralPath $modsDir -ErrorAction SilentlyContinue | Where-Object { $_.Name -notlike '_OwlNoManSky*' -and $_.Name -notlike '.*' } | Sort-Object Name)
    $targets = @()
    if ($ModMode -eq 'All') {
        $targets = $items
    } elseif ($ModMode -eq 'BisectHalf') {
        $half = [Math]::Ceiling($items.Count / 2.0)
        $targets = @($items | Select-Object -First $half)
    } elseif ($ModMode -eq 'KeepSingle') {
        $targets = @($items | Where-Object { $_.Name -ne $TargetMod })
    }

    $rb = Read-RollbackState
    $moved = @($rb.quarantinedMods)
    $planned = @()
    foreach ($it in $targets) {
        $dst = Join-Path $qDir $it.Name
        $planned += "Move $($it.FullName) -> $dst"
        if (-not $DryRun) {
            if (-not (Test-Path -LiteralPath $qDir)) { New-Item -ItemType Directory -Path $qDir -Force | Out-Null }
            Move-Item -LiteralPath $it.FullName -Destination $dst -Force
            $moved += [ordered]@{ src = $it.FullName; dst = $dst }
            Add-Trace 'QuarantineMods' 'OK' "Quarantined mod $($it.Name)"
        }
    }
    if (-not $DryRun) {
        $rb.quarantinedMods = $moved
        Save-RollbackState $rb
    }
    return [ordered]@{ dryRun = [bool]$DryRun; planned = $planned; count = $planned.Count }
}

function Invoke-ResetGraphicsSettings {
    $gfx = Join-Path $GamePath 'Binaries\SETTINGS\TKGRAPHICSSETTINGS.MXML'
    $planned = @()
    if (Test-Path -LiteralPath $gfx) {
        $bak = "$gfx.corrupt_$(Get-Date -Format 'yyyyMMdd_HHmmss').bak"
        $planned += "Backup corrupt $gfx -> $bak (NMS will regenerate clean defaults on launch)"
        if (-not $DryRun) {
            Move-Item -LiteralPath $gfx -Destination $bak -Force
            Add-Trace 'ResetGraphicsSettings' 'OK' "Moved corrupt TKGRAPHICSSETTINGS.MXML to $bak"
        }
    }
    return [ordered]@{ dryRun = [bool]$DryRun; planned = $planned; count = $planned.Count }
}

function Invoke-EnableWerDumps {
    if (-not (Test-IsAdmin)) {
        throw 'Enabling Windows WER LocalDumps requires Administrator privileges.'
    }
    $regPath = 'HKLM:\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps\NMS.exe'
    $dumpDir = Join-Path $env:LOCALAPPDATA 'OwlNoManSky\crash_dumps'
    $planned = @("Configure WER LocalDumps for NMS.exe -> $dumpDir (DumpType=1, DumpCount=5)")
    if (-not $DryRun) {
        New-Item -Path $regPath -Force | Out-Null
        New-Item -Path $dumpDir -ItemType Directory -Force | Out-Null
        Set-ItemProperty -Path $regPath -Name 'DumpFolder' -Value $dumpDir -Type ExpandString
        Set-ItemProperty -Path $regPath -Name 'DumpType' -Value 1 -Type DWord
        Set-ItemProperty -Path $regPath -Name 'DumpCount' -Value 5 -Type DWord
        $rb = Read-RollbackState
        $rb.werChanged = $true
        Save-RollbackState $rb
        Add-Trace 'EnableWerDumps' 'OK' "Configured LocalDumps at $dumpDir"
    }
    return [ordered]@{ dryRun = [bool]$DryRun; planned = $planned; count = $planned.Count }
}

function Invoke-RestoreAll {
    $rb = Read-RollbackState
    $planned = @()
    foreach ($entry in @($rb.quarantinedProxies)) {
        if ($entry.dst -and (Test-Path -LiteralPath $entry.dst)) {
            $planned += "Restore proxy $($entry.dst) -> $($entry.src)"
            if (-not $DryRun) {
                Move-Item -LiteralPath $entry.dst -Destination $entry.src -Force
                Add-Trace 'RestoreAll' 'OK' "Restored proxy $($entry.src)"
            }
        }
    }
    foreach ($entry in @($rb.quarantinedMods)) {
        if ($entry.dst -and (Test-Path -LiteralPath $entry.dst)) {
            $planned += "Restore mod $($entry.dst) -> $($entry.src)"
            if (-not $DryRun) {
                Move-Item -LiteralPath $entry.dst -Destination $entry.src -Force
                Add-Trace 'RestoreAll' 'OK' "Restored mod $($entry.src)"
            }
        }
    }
    if (-not $DryRun) {
        $rb.quarantinedProxies = @()
        $rb.quarantinedMods = @()
        Save-RollbackState $rb
    }
    return [ordered]@{ dryRun = [bool]$DryRun; planned = $planned; count = $planned.Count }
}

function Invoke-WatchStream {
    $deadline = (Get-Date).AddSeconds([Math]::Max(15, $WatchTimeoutSeconds))
    $emitEv = {
        param([string]$Event, $Payload)
        $line = ([ordered]@{
            schemaVersion = '1.0.0'
            event         = $Event
            ts            = (Get-Date).ToString('HH:mm:ss')
            data          = $Payload
        } | ConvertTo-Json -Compress -Depth 5)
        [Console]::Out.WriteLine($line)
        [Console]::Out.Flush()
    }
    & $emitEv 'watch_started' @{ timeoutSeconds = $WatchTimeoutSeconds }
    $trackedPid = $null
    $startTime = $null
    while ((Get-Date) -lt $deadline) {
        $proc = Get-Process -Name 'NMS' -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($proc -and -not $trackedPid) {
            $trackedPid = $proc.Id
            $startTime = Get-Date
            & $emitEv 'process_detected' @{ pid = $trackedPid; name = 'NMS.exe' }
            $ovs = Scan-Overlays
            & $emitEv 'hooks_snapshot' @{ overlays = @($ovs | ForEach-Object { $_.displayName }) }
        } elseif (-not $proc -and $trackedPid) {
            & $emitEv 'process_exited' @{ pid = $trackedPid }
            Start-Sleep -Seconds 3
            $ev = Scan-Events
            $recent = @($ev.appCrashes1000 | Select-Object -First 1)
            if ($recent.Count -gt 0 -and ([datetime]$recent[0].time -ge $startTime.AddSeconds(-5))) {
                & $emitEv 'crash_captured' $recent[0]
            } else {
                & $emitEv 'process_exited_clean' @{ pid = $trackedPid }
            }
            $trackedPid = $null
        } else {
            & $emitEv 'heartbeat' @{ running = [bool]$proc }
        }
        Start-Sleep -Seconds 2
    }
    & $emitEv 'watch_stopped' @{ reason = 'timeout' }
}

function Write-Envelope([bool]$Ok, $Data, [string]$ErrMsg = '') {
    $envObj = [ordered]@{
        schemaVersion = '1.0.0'
        ok            = $Ok
        action        = $Action
        isAdmin       = (Test-IsAdmin)
        error         = $ErrMsg
        data          = $Data
        auditTrace    = $script:AuditTrace
    }
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [Console]::OutputEncoding = $utf8
    [Console]::Out.WriteLine(($envObj | ConvertTo-Json -Depth 10 -Compress))
}

try {
    if ($Action -eq 'WatchStream') {
        Invoke-WatchStream
        exit 0
    }
    $result = switch ($Action) {
        'Scan'                  { Invoke-Scan }
        'KillOverlays'          { Invoke-KillOverlays }
        'QuarantineProxies'     { Invoke-QuarantineProxies }
        'QuarantineMods'        { Invoke-QuarantineMods }
        'ResetGraphicsSettings' { Invoke-ResetGraphicsSettings }
        'EnableWerDumps'        { Invoke-EnableWerDumps }
        'RestoreAll'            { Invoke-RestoreAll }
        'ExportReport'          {
            $snap = Invoke-Scan
            $dest = if ($OutputPath) { $OutputPath } else { Join-Path ([Environment]::GetFolderPath('Desktop')) "OwlNoManSky_CrashGuard_$(Get-Date -Format 'yyyyMMdd_HHmmss').txt" }
            $lines = @(
                "OwlNoManSky — Vulkan Crash Guard Report",
                "Generated: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
                "GameDir:   $($snap.gameDir)",
                "Severity:  $($snap.verdict.severity)",
                "Headline:  $($snap.verdict.headline)",
                "Explain:   $($snap.verdict.explanation)",
                "Evidence:",
                ($snap.verdict.evidence | ForEach-Object { "  - $_" }),
                "Crashes (1000): $($snap.events.appCrashes1000.Count) | WER (1001): $($snap.events.werReports1001) | TDR (4101): $($snap.events.gpuTdr4101)"
            )
            [IO.File]::WriteAllText($dest, ($lines -join "`r`n"), (New-Object System.Text.UTF8Encoding($false)))
            [ordered]@{ outputPath = $dest }
        }
    }
    if ($Json) {
        Write-Envelope $true $result ''
    } else {
        Write-Output ($result | ConvertTo-Json -Depth 6)
    }
} catch {
    $msg = $_.Exception.Message
    Add-Trace $Action 'ERROR' $msg
    if ($Json) {
        Write-Envelope $false $null $msg
    } else {
        Write-Error $msg
    }
    exit 1
}
