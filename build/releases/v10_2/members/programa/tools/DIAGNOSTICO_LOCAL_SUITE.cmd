@echo off
setlocal DisableDelayedExpansion
set "LS_DIAG_FEEDBACK_COUNTS="
set "LS_DIAG_SOURCE=%~f0"
set "LS_DIAG_ROOT=%~1"
set "LS_DIAG_OUT=%~2"
set "LS_DIAG_MODE=%~3"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -Sta -Command "$ErrorActionPreference='Stop'; $src=[IO.File]::ReadAllText($env:LS_DIAG_SOURCE,[Text.Encoding]::UTF8); $tag=[char]10+'#==LOCAL-SUITE-COLETOR=='+[char]13+[char]10; $at=$src.IndexOf($tag,[StringComparison]::Ordinal); if($at -lt 0){exit 3}; $argsColeta=@{}; if($env:LS_DIAG_ROOT){$argsColeta.InstallRoot=$env:LS_DIAG_ROOT}; if($env:LS_DIAG_OUT){$argsColeta.OutputDir=$env:LS_DIAG_OUT}; if($env:LS_DIAG_MODE -ieq '/quiet'){$argsColeta.Quiet=$true}; & ([scriptblock]::Create($src.Substring($at+$tag.Length))) @argsColeta"
exit /b %errorlevel%
#==LOCAL-SUITE-COLETOR==
[CmdletBinding()]
param(
    [string]$InstallRoot,
    [string]$OutputDir,
    [switch]$Quiet
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$clock = [Diagnostics.Stopwatch]::StartNew()
$utf8 = New-Object Text.UTF8Encoding($false)

function Show-Message([string]$Message) {
    if (!$Quiet) {
        try {
            Add-Type -AssemblyName System.Windows.Forms
            [void][Windows.Forms.MessageBox]::Show($Message, 'Local Suite')
        } catch { [Console]::Error.WriteLine($Message) }
    }
}

function Test-LocalPath([string]$Path) {
    if (!$Path -or $Path -notmatch '^[a-zA-Z]:[\\/]') { return $false }
    $drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($Path))
    return $drive.DriveType -in @('Fixed','Removable','Ram')
}

function Test-PlainPath([string]$Path) {
    # GUARDA: nunca segue junctions/symlinks, inclusive em ancestrais.
    try {
        $full = [IO.Path]::GetFullPath($Path)
        if (!(Test-LocalPath $full)) { return $false }
        $root = [IO.Path]::GetPathRoot($full)
        $at = $root
        foreach ($part in $full.Substring($root.Length).Split('\')) {
            if (!$part) { continue }
            $at = [IO.Path]::Combine($at, $part)
            if (([IO.File]::GetAttributes($at) -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
                return $false
            }
        }
        return $true
    } catch { return $false }
}

function Read-BoundedText([string]$Path, [int]$Limit, [switch]$Tail) {
    if (!(Test-PlainPath $Path)) { return $null }
    $stream = $null
    try {
        $stream = [IO.File]::Open($Path, 'Open', 'Read', [IO.FileShare]7)
        $size = $stream.Length
        if ($size -gt $Limit -and !$Tail) { return $null }
        $count = [int][Math]::Min([long]$Limit, $size)
        if ($size -gt $count) { [void]$stream.Seek(-$count, 'End') }
        $bytes = New-Object byte[] $count
        $used = 0
        while ($used -lt $count) {
            $got = $stream.Read($bytes, $used, $count - $used)
            if (!$got) { break }
            $used += $got
        }
        $s = $utf8.GetString($bytes, 0, $used).TrimStart([char]0xFEFF)
        if ($size -gt $count) {
            $newline = $s.IndexOf([char]10)
            if ($newline -lt 0) { return '' }
            return $s.Substring($newline + 1)
        }
        return $s
    } catch { return $null } finally { if ($stream) { $stream.Dispose() } }
}

function Read-Object([string]$Path) {
    try {
        $raw = Read-BoundedText $Path 131072
        if ($raw) { return ConvertFrom-Json -InputObject $raw -ErrorAction Stop }
    } catch {}
}

function Get-VersionValue($Value, [switch]$Package) {
    if ($Value -isnot [string]) { return $null }
    $pattern = '\A\d{1,2}\.\d{1,3}(?:\.\d{1,4})?\z'
    if ($Package) { $pattern = '\A\d{1,2}\.\d{1,3}(?:\.\d{1,6}){0,2}(?:\+(?:cu\d{2,4}|cpu))?\z' }
    if ($Value -cmatch $pattern) { return $Value }
    return $null
}

function Get-CountValue($Value) {
    if (($Value -is [int] -or $Value -is [long]) -and $Value -ge 0 -and $Value -le 2147483647) {
        return [long]$Value
    }
    return $null
}

function Get-MemorySnapshot {
    $r = [ordered]@{source='unavailable'; physical_total_mib=$null; available_mib=$null;
        committed_mib=$null; commit_limit_mib=$null; commit_peak_mib=$null; commit_free_mib=$null}
    try {
        if (!('LocalSuiteDiagnostics.Perf' -as [type])) {
            Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
namespace LocalSuiteDiagnostics {
    [StructLayout(LayoutKind.Sequential)]
    public struct PerformanceInfo {
        public uint Size;
        public UIntPtr CommitTotal, CommitLimit, CommitPeak, PhysicalTotal, PhysicalAvailable;
        public UIntPtr SystemCache, KernelTotal, KernelPaged, KernelNonpaged, PageSize;
        public uint HandleCount, ProcessCount, ThreadCount;
    }
    public static class Perf {
        [DllImport("psapi.dll", SetLastError=true)]
        public static extern bool GetPerformanceInfo(out PerformanceInfo value, uint size);
    }
}
'@
        }
        $info = New-Object LocalSuiteDiagnostics.PerformanceInfo
        if (![LocalSuiteDiagnostics.Perf]::GetPerformanceInfo([ref]$info, [Runtime.InteropServices.Marshal]::SizeOf($info))) { throw 'perf' }
        $page = $info.PageSize.ToUInt64()
        $r.physical_total_mib = [long][Math]::Floor(($info.PhysicalTotal.ToUInt64() * $page) / 1MB)
        $r.available_mib = [long][Math]::Floor(($info.PhysicalAvailable.ToUInt64() * $page) / 1MB)
        $r.committed_mib = [long][Math]::Floor(($info.CommitTotal.ToUInt64() * $page) / 1MB)
        $r.commit_limit_mib = [long][Math]::Floor(($info.CommitLimit.ToUInt64() * $page) / 1MB)
        $r.commit_peak_mib = [long][Math]::Floor(($info.CommitPeak.ToUInt64() * $page) / 1MB)
        $r.commit_free_mib = $r.commit_limit_mib - $r.committed_mib
        $r.source = 'windows_performance_info'
    } catch {
        try {
            $perf = Get-CimInstance -ClassName Win32_PerfFormattedData_PerfOS_Memory -Property AvailableMBytes,CommittedBytes,CommitLimit -OperationTimeoutSec 3
            if ($null -ne $perf.AvailableMBytes -and $perf.CommitLimit -gt 0) {
                $r.available_mib = [long]$perf.AvailableMBytes
                $r.committed_mib = [long][Math]::Floor($perf.CommittedBytes / 1MB)
                $r.commit_limit_mib = [long][Math]::Floor($perf.CommitLimit / 1MB)
                $r.commit_free_mib = $r.commit_limit_mib - $r.committed_mib
                $r.source = 'windows_performance_counters'
            }
        } catch {}
    }
    return $r
}

function Get-Drives {
    $r = [ordered]@{}
    foreach ($entry in @(@('installation',$InstallRoot),@('temporary',[IO.Path]::GetTempPath()),@('downloads',$OutputDir))) {
        $d = $null
        try {
            if (Test-LocalPath $entry[1]) {
                $drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($entry[1]))
                $d = [ordered]@{available_mib=[long][Math]::Floor($drive.AvailableFreeSpace / 1MB);
                    capacity_mib=[long][Math]::Floor($drive.TotalSize / 1MB)}
            }
        } catch {}
        $r[$entry[0]] = $d
    }
    return $r
}

function Get-Graphics {
    $r = [ordered]@{source='unavailable'; adapters=@(); dedicated_used_mib=$null; shared_used_mib=$null}
    try {
        $base = 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}'
        for ($i = 0; $i -lt 16; $i++) {
            try {
                $driver = Get-ItemProperty -LiteralPath (Join-Path $base $i.ToString('D4'))
                $vendor = 'other'
                if ($driver.ProviderName -match 'NVIDIA') { $vendor = 'nvidia' }
                elseif ($driver.ProviderName -match 'Advanced Micro Devices|AMD') { $vendor = 'amd' }
                elseif ($driver.ProviderName -match 'Intel') { $vendor = 'intel' }
                elseif ($driver.ProviderName -match 'Microsoft') { $vendor = 'microsoft' }
                $vram = $driver.'HardwareInformation.qwMemorySize'
                $mib = $null
                if ($vram -is [byte[]] -and $vram.Length -eq 8) { $vram = [BitConverter]::ToUInt64($vram,0) }
                if ($vram -is [long] -or $vram -is [uint64]) {
                    if ($vram -gt 0) { $mib = [long][Math]::Floor($vram / 1MB) }
                }
                $reported = $null
                $legacy = $driver.'HardwareInformation.MemorySize'
                if ($legacy -is [int] -and $legacy -ne 0) {
                    $reported = [long][Math]::Floor([BitConverter]::ToUInt32([BitConverter]::GetBytes($legacy),0) / 1MB)
                } elseif ($legacy -is [byte[]] -and $legacy.Length -eq 4) {
                    $reported = [long][Math]::Floor([BitConverter]::ToUInt32($legacy,0) / 1MB)
                }
                $version = Get-VersionValue $driver.DriverVersion -Package
                $device = $null
                if ($driver.MatchingDeviceId -match '^(?i:pci)\\ven_([0-9a-fA-F]{4})&dev_([0-9a-fA-F]{4})(?:&|$)') {
                    $device = ($Matches[1] + ':' + $Matches[2]).ToUpperInvariant()
                }
                $r.adapters += [ordered]@{vendor=$vendor; pci_device_type=$device; driver_version=$version; registry_vram_mib=$mib; legacy_reported_mib=$reported}
            } catch {}
        }
        if ($r.adapters.Count) { $r.source = 'windows_display_class_registry' }
    } catch {}
    try {
        $usage = @(Get-CimInstance -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory -Property DedicatedUsage,SharedUsage -OperationTimeoutSec 3)
        if ($usage.Count) {
            $dedicated = 0.0
            $shared = 0.0
            foreach ($item in $usage) {
                if ($null -eq $item.DedicatedUsage -or $null -eq $item.SharedUsage) { throw 'unavailable' }
                $dedicated += [double]$item.DedicatedUsage
                $shared += [double]$item.SharedUsage
            }
            $r.dedicated_used_mib = [long][Math]::Floor($dedicated / 1MB)
            $r.shared_used_mib = [long][Math]::Floor($shared / 1MB)
        }
    } catch {}
    return $r
}

function Get-PageFiles {
    $r = [ordered]@{source='unavailable'; files=$null; allocated_mib=$null; used_mib=$null; peak_used_mib=$null; configuration=$null}
    try {
        $cfg = (Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Memory Management' -Name PagingFiles).PagingFiles
        $r.configuration = 'configured'
        if (!$cfg) { $r.configuration = 'none_listed' }
        elseif (@($cfg | Where-Object { $_ -match '\s0\s+0$|^\?:' }).Count) { $r.configuration = 'system_managed_entry' }
    } catch {}
    try {
        $files = @(Get-CimInstance -ClassName Win32_PageFileUsage -Property AllocatedBaseSize,CurrentUsage,PeakUsage -OperationTimeoutSec 3)
        $r.source = 'windows_pagefile_usage'
        $r.files = $files.Count
        $r.allocated_mib = 0L
        $r.used_mib = 0L
        $r.peak_used_mib = 0L
        foreach ($item in $files) {
            $r.allocated_mib += [long]$item.AllocatedBaseSize
            $r.used_mib += [long]$item.CurrentUsage
            $r.peak_used_mib += [long]$item.PeakUsage
        }
    } catch {}
    return $r
}

function Get-Workers {
    $r = [ordered]@{matched=0; inaccessible=0; private_mib=0L; working_set_mib=0L}
    $prefix = $InstallRoot.TrimEnd('\') + '\'
    foreach ($name in 'python','pythonw','TotalSegmentator','nnUNetv2_predict') {
        foreach ($process in @([Diagnostics.Process]::GetProcessesByName($name))) {
            try {
                if ($process.MainModule.FileName.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
                    $r.matched++
                    $r.private_mib += [long][Math]::Floor($process.PrivateMemorySize64 / 1MB)
                    $r.working_set_mib += [long][Math]::Floor($process.WorkingSet64 / 1MB)
                }
            } catch { $r.inaccessible++ } finally { $process.Dispose() }
        }
    }
    return $r
}

function Get-ExhaustionEvents {
    $r = [ordered]@{window_hours=24; matches=$null; capped=$false}
    try {
        $filter = @{LogName='System'; ProviderName='Microsoft-Windows-Resource-Exhaustion-Detector'; Id=2004; StartTime=[datetime]::Now.AddDays(-1)}
        $events = @(Get-WinEvent -FilterHashtable $filter -MaxEvents 32)
        $r.matches = $events.Count
        $r.capped = $events.Count -eq 32
    } catch {
        if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound,*') { $r.matches = 0 }
    }
    return $r
}

function Get-Plugin([string]$Name) {
    $base = Join-Path $InstallRoot ('Plugins\' + $Name)
    $file = Join-Path $base 'installation.json'
    $s = Read-Object $file
    $state = 'absent'
    if ($s) {
        $state = 'unrecognized'
        foreach ($choice in 'ready','active','installed','prepared','pending','installing','failed','inactive','committed') {
            if ($s.state -ceq $choice) { $state = $choice; break }
        }
    } elseif (Test-PlainPath $file) { $state = 'unreadable' }
    $code = Get-VersionValue $s.active_version
    $bundle = Get-VersionValue $s.resource_bundle_version
    $r = [ordered]@{receipt_state=$state; active_code_version=$code; active_code_directory_exists=$false;
        weight_bundle_version=$bundle; resource_receipt_declared=$false; maintenance_state=$null; maintenance_code=$null}
    if ($code) {
        $r.active_code_directory_exists = Test-PlainPath (Join-Path $base ('versions\' + $code))
    }
    $r.resource_receipt_declared = [bool]($s.resources -or ($s.reports_installed -is [bool] -and $s.reports_installed))
    $status = Read-Object (Join-Path $base 'external-status.json')
    foreach ($choice in 'pending','running','ready','completed','failed','error','interrupted','staging','cancelled','waiting') {
        if ($status.state -ceq $choice) { $r.maintenance_state = $choice }
    }
    foreach ($code in 'DOWNLOAD_FAILED','INSTALL_FAILED','BUNDLE_INCOMPLETE','LOCAL_RESOURCES_MISSING','WRONG_PLUGIN','BASE_UNSUPPORTED','INTEGRITY_FAILED','NO_SPACE','DISK_FULL') {
        if ($status.code -ceq $code -or $status.error.code -ceq $code) { $r.maintenance_code = $code }
    }
    return $r
}

function Get-Packages {
    $site = Join-Path $InstallRoot 'python\Lib\site-packages'
    $packages = [ordered]@{}
    $modules = [ordered]@{numpy='numpy'; scipy='scipy'; pydicom='pydicom'; nibabel='nibabel';
        torch='torch'; totalsegmentator='totalsegmentator'; nnunetv2='nnunetv2'; simpleitk='SimpleITK';
        rt_utils='rt_utils'; opencv_python='cv2'; scikit_image='skimage'; monai='monai'}
    foreach ($name in $modules.Keys) {
        $packages[$name] = [ordered]@{module_present=(Test-PlainPath (Join-Path $site $modules[$name])); metadata_version=$null}
    }
    try {
        if (Test-PlainPath $site) {
            foreach ($dir in [IO.Directory]::EnumerateDirectories($site,'*.dist-info')) {
                $leaf = [IO.Path]::GetFileName($dir)
                if ($leaf -match '^([a-z0-9_]+)-([^\s]+)\.dist-info$' -and $packages.Contains($Matches[1])) {
                    $key = $Matches[1]
                    $ver = $Matches[2]
                    $packages[$key].metadata_version = Get-VersionValue $ver -Package
                }
                if ($clock.Elapsed.TotalSeconds -gt 35) { break }
            }
        }
    } catch {}
    return $packages
}

function Get-EngineHistory {
    $s = Read-Object (Join-Path $InstallRoot 'calibracao\memoria-motor-v1.json')
    if (!(($s.schema -is [long] -or $s.schema -is [int]) -and $s.schema -eq 1)) { return $null }
    $r = [ordered]@{}
    foreach ($phase in 'inference','postprocess','write_full','write_study','write_other','pipeline') {
        $p = $s.phases.$phase
        if ($null -eq $p) { continue }
        $v = [ordered]@{}
        foreach ($k in 'samples','available_min_mib','commit_free_min_mib','private_max_mib','working_set_max_mib','physical_total_mib','commit_limit_mib') {
            $v[$k] = Get-CountValue $p.$k
        }
        $r[$phase] = $v
    }
    return $r
}

function Add-Signals($Summary, [string]$Body, [string]$Source) {
    if (!$Body) { return }
    $memoryError = '(?<![a-z])(?:_Array)?MemoryError\b|Unable to allocate|not enough memory|std::bad_alloc|WinError (?:8|14|1455)\b|Errno 12\b|cannot allocate memory|commit limit'
    $gpuError = 'CUDA(?: error:)? out of memory|torch\.cuda\.OutOfMemoryError'
    $patterns = [ordered]@{allocation=$memoryError;
        gpu_memory=$gpuError; disk_full='WinError 112\b|Errno 28\b|ENOSPC|No space left on device';
        access_denied='PermissionError|WinError 5\b|Errno 13\b|acesso negado'; invalid_dicom='InvalidDicomError';
        missing_referenced_image='not present for creating 3D Image'; invalid_decimal='Invalid value for VR DS|exceeds the maximum length of 16 allowed for VR DS';
        upload_size='HTTP\s*413|413 Request Entity Too Large'; download_failed='\bDOWNLOAD_FAILED\b';
        install_failed='\bINSTALL_FAILED\b'; delivery_failed='O CONJUNTO ENTREGUE NAO SAIU'}
    foreach ($key in $patterns.Keys) {
        $hits = [regex]::Matches($Body, $patterns[$key], 'IgnoreCase')
        $Summary.matches[$key] += $hits.Count
    }
    $families = [ordered]@{aorta_great_arteries='aorta|great[_ ]?arteries|compostos de vaso'; skin='\bskin(?:_|\b)|\bpele\b';
        chest_wall_ribs='chestwall|chest_wall|costel|esqueleto_toracico'; bowel='bag_bowel|\bbowel\b';
        cardiac='\bheart(?:_|\b)|pericard'; iliac='iliac_crest'; lung='\blungs?(?:_|\b)|pulm[oa]'; cervical='parotid|mandib|\blnl';}
    $stages = [ordered]@{smoothing='suaviza|smooth'; construction='segunda passada'; cropping='recorte|clip';
        finishing='acabamento'; single_contour='um contorno por corte'; delivery='CONJUNTO ENTREGUE NAO SAIU'}
    $inTrace = $false
    $traceStage = $null
    $traceFamily = $null
    foreach ($rawLine in ($Body -split '\r?\n')) {
        $line = $rawLine -replace '^\[\d\d/\d\d \d\d:\d\d:\d\d\] ', ''
        if ($line -match '^\s*Traceback \(most recent call last\):\s*$') {
            $inTrace = $true
            $traceStage = $null
            $traceFamily = $null
            $frame = ''
            continue
        }
        if ($inTrace -and $line -match '^\s+File "(?:<caminho>|(?:[^"]*[\\/])?engine\.py)", line \d+, in ([A-Za-z0-9_]+)\s*$') {
            $function = $Matches[1]
            $frame = $function
            if ($function -in '_suavizar_individuais','_suavizar_construcoes','suavizar_em_grupos','_suavizar_contornos') { $traceStage = 'smoothing' }
            if ($function -in 'acabamentos_terminais','_trocar_mascara_terminal') { $traceStage = 'finishing' }
            if ($function -eq 'recortar_aorta_dos_vizinhos') { $traceStage = 'cropping'; $traceFamily = 'aorta_great_arteries' }
            if ($function -in '_construir_bag_bowel','_construir_bag_bowel_oar') { $traceFamily = 'bowel' }
            if ($function -in '_construir_coracao','_construir_pericardio') { $traceFamily = 'cardiac' }
            if ($function -eq '_construir_cristas_iliacas') { $traceFamily = 'iliac' }
            if ($function -eq '_construir_pulmoes') { $traceFamily = 'lung' }
            continue
        }
        if ($inTrace -and $line -match '^\s+File "' ) { $frame = ''; continue }
        if ($inTrace -and $frame -eq 'acabamentos_terminais' -and $line.Trim() -ceq 'masks[aorta] = ao & ~es') {
            $traceFamily = 'aorta_great_arteries'
            continue
        }
        $exception = $line -match '^\s*(?:[A-Za-z_]\w*\.)*(?:[A-Za-z_]\w*(?:Error|Exception)|Exception|KeyboardInterrupt|SystemExit)(?::|\s*$)'
        if ($inTrace -and $line -match '^\s' -and !$exception) { continue }
        $wasTrace = $inTrace -and $exception
        $inTrace = $false
        if ($line -notmatch "$memoryError|$gpuError") { continue }
        $Summary.oom_lines_by_source[$Source]++
        $familyFound = $false
        $stageFound = $false
        foreach ($key in $families.Keys) {
            if ($line -match $families[$key]) { $Summary.oom_lines_by_family[$key]++; $familyFound = $true }
        }
        foreach ($key in $stages.Keys) {
            if ($line -match $stages[$key]) { $Summary.oom_lines_by_stage[$key]++; $stageFound = $true }
        }
        if (!$familyFound -and $wasTrace -and $traceFamily) {
            $Summary.oom_lines_by_family[$traceFamily]++; $familyFound = $true
        }
        if (!$stageFound -and $wasTrace -and $traceStage) {
            $Summary.oom_lines_by_stage[$traceStage]++; $stageFound = $true
        }
        if (!$familyFound) { $Summary.oom_family_unknown++ }
        if (!$stageFound) { $Summary.oom_stage_unknown++ }
    }
    foreach ($m in [regex]::Matches($Body, '(?i)Unable to allocate\s+(\d{1,8}(?:\.\d{0,3})?)\s+(KiB|MiB|GiB)')) {
        $v = [double]::Parse($m.Groups[1].Value, [Globalization.CultureInfo]::InvariantCulture)
        if ($m.Groups[2].Value -ieq 'GiB') { $v *= 1024 }
        if ($m.Groups[2].Value -ieq 'KiB') { $v /= 1024 }
        $v = [long][Math]::Ceiling($v)
        if ($Summary.max_refused_allocation_mib -lt $v) { $Summary.max_refused_allocation_mib = $v }
    }
}

function Get-PerformanceSamples([string]$Body) {
    $events = New-Object 'Collections.Generic.List[object]'
    $tasks = @('total_v2','total_v3','total_mr','head_glands_cavities','headneck_muscles',
        'headneck_bones_vessels','head_muscles','craniofacial_structures','oculomotor_muscles','teeth',
        'trunk_cavities','breasts','pleural_pericard_effusion','lung_vessels',
        'lung_nodules','abdominal_muscles','vertebrae_body','vertebrae_mr','hip_implant',
        'liver_segments','liver_segments_mr','liver_lesions','liver_lesions_mr')
    $datasets = @(113,115,117,260,291,292,293,294,295,297,298,300,305,315,343,351,527,
        570,576,589,591,756,775,776,777,778,779,831,832,833,834,835,850,851,852,913,952)
    $steps = [ordered]@{derivadas='derived';'acabamentos terminais e raster final do TPS'='raster';
        'serie, grade e imagem'='image_grid'; 'fora do corpo, contencao e desconto'='clipping';
        'suavizacao (duas passadas) e compostos'='smoothing'; 'acabamentos terminais'='finishing';
        'mascara em contorno (add_roi)'='contours'; sobreposicao='overlap'; 'descricao das ROIs'='description';
        'plausibilidade (volume e pecas soltas)'='plausibility'; 'densidade (sustentacao)'='density';
        gravacao='writing'}
    $pending = 0
    foreach ($line in $Body.Split([char]10)) {
        if ($events.Count -gt 512) { $events.RemoveRange(0,256) }
        if ($line.Length -gt 8192 -or $line -match '===\s*s[eé]rie') { continue }
        if ($line -match '\bNV-Segment-CT fila: (\d{1,3}) estrutura\(s\), (cpu|cuda(?::\d+)?|gpu), (\d{1,5}(?:\.\d{1,4})?) s\b') {
            $device=if ($Matches[2] -eq 'cpu') {'cpu'} else {'gpu'}
            $events.Add(@{kind='click_ai_queue';device=$device;seconds=[double]$Matches[3];structures=[int]$Matches[1]})
        } elseif ($line -match '\bNV-Segment-CT: (cpu|cuda(?::\d+)?|gpu), (\d{1,5}(?:\.\d{1,4})?) s, (\d{1,7}) MiB\b') {
            $device=if ($Matches[1] -eq 'cpu') {'cpu'} else {'gpu'}
            $events.Add(@{kind='click_ai';device=$device;seconds=[double]$Matches[2];peak_mib=[int]$Matches[3]})
        } elseif ($line -match 'arranque local \[(cache_tasks|pid|registro|registros_antigos|fila|acervo|status)\] (\d{1,5}(?:\.\d{1,3})?) s') {
            $events.Add(@{kind='startup_local';step=$Matches[1];seconds=[double]$Matches[2]})
        } elseif ($line -match 'arranque \[(\d{1,2})/(\d{1,2})\]' -and [int]$Matches[1] -le [int]$Matches[2]) {
            $pending = [int]$Matches[1]
        } elseif ($pending -and $line -match '\((\d{1,4}(?:\.\d{1,3})?) s\)') {
            $events.Add(@{kind='startup_step';step=$pending;seconds=[double]$Matches[1]}); $pending=0
        } elseif ($line -match 'ultimos processamentos:\s*(\d{1,7}) serie\(s\).*?,\s*(\d{1,7}) ainda no lugar') {
            $events.Add(@{kind='archive';total=[int]$Matches[1];available=[int]$Matches[2]})
        } elseif ($line -match '\bTS\s+([a-z0-9_]{1,48})\s+dispositivo:') {
            $task=$Matches[1].ToLowerInvariant()
            if ($tasks -contains $task) {
                $device=if ($line -match '\b(?:cuda|gpu)\b') {'gpu'} elseif ($line -match '\bcpu\b') {'cpu'} else {'unknown'}
                $events.Add(@{kind='device';task=$task;device=$device})
            }
        } elseif ($line -match 'CAIU PARA CPU|refazendo a task INTEIRA em CPU') {
            $kind=if ($line -match 'refazendo') {'cpu_retry'} else {'cpu_fallback'}
            $events.Add(@{kind=$kind})
        } elseif ($line -match 'memoria apertada:\s*(\d{1,3}(?:\.\d)?) GB livres de (\d{1,3}(?:\.\d)?)') {
            $events.Add(@{kind='memory_pressure';free_gb=[double]$Matches[1];total_gb=[double]$Matches[2]})
        } elseif ($line -match '\b(Predicted|Resampled|Saved) in\s+(\d{1,6}(?:\.\d{1,4})?)\s*s\b') {
            $events.Add(@{kind=$Matches[1].ToLowerInvariant();seconds=[double]$Matches[2]})
        } elseif ($line -match 'por passo:\s*(.+)') {
            $timings=$Matches[1]
            foreach ($step in $steps.Keys) {
                $pattern='(?:^|;\s*)'+[regex]::Escape($step)+'\s+(\d{1,5}(?:\.\d+)?) s(?:;|$)'
                if ($timings -match $pattern) {
                    $events.Add(@{kind='post_step';step=$steps[$step];seconds=[double]$Matches[1]})
                }
            }
        } elseif ($line -match 'cache por task.*?(\d{1,7}) entrada\(s\)') {
            $events.Add(@{kind='task_cache';entries=[int]$Matches[1]})
        } elseif ($line -match 'cache por task desligado') {
            $events.Add(@{kind='task_cache_disabled'})
        } elseif ($line -match 'janelas\|dataset=(?:Dataset)?(\d{3})(?:_[a-z0-9_]+)?(?:\|ordem=\d{1,4}\|segundos=\d+(?:\.\d+)?)?\|n=(\d{1,7})\b') {
            $dataset=[int]$Matches[1]; $windows=[int]$Matches[2]
            if ($datasets -contains $dataset) { $events.Add(@{kind='windows';dataset=$dataset;count=$windows}) }
        }
    }
    if ($events.Count -gt 256) { return $events.GetRange($events.Count-257,257).ToArray() }
    return $events.ToArray()
}

function Add-PerformanceLog($Summary, [string]$Source, [string]$Body) {
    $samples = @(Get-PerformanceSamples $Body)
    if (!$samples.Count) { return }
    $capped = $samples.Count -gt 256
    if ($capped) { $samples = $samples[-256..-1] }
    $Summary.performance_logs.Add(@{source=$Source;events=$samples;capped=$capped})
}

function Get-PerformanceFiles([string]$Pattern, [int]$Limit=16) {
    $default = Join-Path $InstallRoot 'calibracao\desempenho'
    $dir = if ($env:RADAI_DESEMPENHO_DIR) { $env:RADAI_DESEMPENHO_DIR } else { $default }
    try {
        $dir = [IO.Path]::GetFullPath($dir)
        $rootPrefix = [IO.Path]::GetFullPath($InstallRoot).TrimEnd('\') + '\'
        if (!$dir.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase) -or !(Test-PlainPath $dir)) { return }
        [IO.DirectoryInfo]::new($dir).EnumerateFiles($Pattern) |
            Sort-Object LastWriteTimeUtc -Descending | Select-Object -First $Limit
    } catch {}
}

function Get-BundleVersion {
    $origem = $null
    $provenancePath = Join-Path $InstallRoot 'bundle-origem.json'
    if (Test-PlainPath $provenancePath) {
        $origem = Read-Object $provenancePath
        if ($origem -isnot [pscustomobject] -or $origem.source -ceq 'pending') { return $null }
    }
    $pattern = '\A[0-9]+(?:\.[0-9]+){1,3}\z'
    $path = Join-Path $InstallRoot 'pacote.json'
    if (Test-PlainPath $path) {
        $data = Read-Object $path
        if ($data.schema -ceq 'local-suite/resource-package/1' -and $data.component -ceq 'principal' -and
            $data.version -is [string] -and $data.version -cmatch $pattern) {
            return $data.version
        }
        return $null
    }
    if ($null -ne $origem -and @($origem.PSObject.Properties).Count) {
        if ($origem.schema -cne 'local-suite/installed-bundle/1' -or $origem.product -cne 'principal') { return $null }
        if (($null -eq $origem.source -or $origem.source -ceq 'offline') -and
            $origem.version -is [string] -and $origem.version -cmatch $pattern) { return $origem.version }
        if ($origem.source -cne 'online' -or $null -ne $origem.version) { return $null }
    }
    $manifest = Read-BoundedText (Join-Path $InstallRoot 'MANIFESTO.txt') 1048576
    if ($manifest -and $manifest.Substring(0,[Math]::Min(16384,$manifest.Length)) -match
        '(?im)^\s*Vers[aã]o[. \t]*:[ \t]*([0-9]+(?:\.[0-9]+){1,3})[ \t]*\r?$') { return $Matches[1] }
    return $null
}

function Get-DeliverySamples {
    $infix = @{oar='';full='FULL_';fast='FAST_';ts='TS_';nv='NV_';cads='CADS_';mse='MSE_';
        hnl='HNL_';orb='ORB_';tth='TTH_';lvs='LVS_';lvl='LVL_';nod='NOD_';lsg='LSG_';
        lls='LLS_';vbd='VBD_';hip='HIP_';vmr='VMR_';lsm='LSM_';llm='LLM_'}
    foreach ($file in (Get-PerformanceFiles 'serie-*.json' 200)) {
        $record=Read-Object $file.FullName
        $parts=@(foreach ($part in @($record.arquivos) | Select-Object -First 64) {
            $cod=$part.conjunto
            if ($cod -isnot [string] -or !$infix.ContainsKey($cod)) { continue }
            $bytes=Get-CountValue $part.bytes
            if ($null -ne $bytes) {
                @{set=$cod.ToLowerInvariant();bytes=$bytes;masked_name=('RS_RadAI_'+$infix[$cod]+'XXXXXXXX.dcm')}
            }
        })
        $peak=Get-CountValue $record.commit_estacao_pico_mib
        $row = [ordered]@{files=$parts;system_commit_peak_mib=$peak}
        if ($record.schema -ceq 'local-suite.performance/2') {
            if ($record.suite_version -is [string] -and $record.suite_version -cmatch '\A[0-9]{1,4}(?:\.[0-9]{1,4}){1,3}\z') {
                $row.suite_version=$record.suite_version
            }
            if (@('CT','MR') -ccontains $record.serie.modalidade) { $row.modality=$record.serie.modalidade }
            if (@('fast','auto','perso','personalizado','custom') -ccontains $record.modo) { $row.mode=$record.modo }
            foreach ($key in 'segundos_totais','fila_s') {
                $n = $record.$key
                if (($n -is [ValueType]) -and $n -isnot [bool] -and $n -ge 0 -and $n -lt 1e9) { $row[$key]=[double]$n }
            }
            foreach ($key in 'forma_zyx','espacamento_zyx_mm') {
                $numbers = @(foreach ($n in @($record.serie.$key)) {
                    if (($n -is [ValueType]) -and $n -isnot [bool] -and $n -gt 0 -and $n -le 65535) { [Math]::Round([double]$n,3) }
                })
                if ($numbers.Count -eq 3 -and @($record.serie.$key).Count -eq 3) { $row[$key]=$numbers }
            }
            if (@('leve','medio','alto','extra','maximo','ultra') -ccontains $record.esforco) { $row.esforco=$record.esforco }
            $allow = @('total','total_v2','total_v3','total_mr','body','cranio_buti','hnlnl','cads_558','cubero_hn','cads_556_prostate','moose_lv','craniofacial_structures','head_glands_cavities','headneck_bones_vessels','headneck_muscles','head_muscles','trunk_cavities','pleural_pericard_effusion','lung_vessels','breasts','abdominal_muscles','liver_segments','liver_segments_mr','lung_nodules','liver_lesions','liver_lesions_mr','teeth','vertebrae_body','vertebrae_mr','oculomotor_muscles','hip_implant')
            $row.tasks = @(
                foreach ($task in $record.tasks.PSObject.Properties) {
                    if ($allow -cnotcontains $task.Name) { continue }
                    $v = $task.Value
                    $sample = [ordered]@{task=$task.Name}
                    foreach ($key in 'segundos','commit_mb','ws_mb','gpu_free_min_mib','gpu_total_mib','gpu_samples','torch_peak_mib','torch_reserved_peak_mib') {
                        $n = $v.$key
                        if (($n -is [ValueType]) -and $n -isnot [bool] -and $n -ge 0 -and $n -lt 1e9) { $sample[$key]=[double]$n }
                    }
                    foreach ($key in 'recuo_cpu','cache') { if ($v.$key -is [bool]) { $sample[$key]=$v.$key } }
                    if (@('cpu','gpu','cuda','mps','gpu_resultado_na_cpu') -ccontains $v.dispositivo) { $sample.device=$v.dispositivo }
                    if (@('cpu','gpu','gpu_resultado_na_cpu') -ccontains $v.plano) { $sample.planned_device=$v.plano }
                    if ($v.tentativas -is [array]) { $sample.attempts=[Math]::Min(1000,$v.tentativas.Count) }
                    $sample.model_events=@(foreach ($evt in @($v.eventos) | Select-Object -First 40) {
                        if ($null -eq $evt -or @('pacote_incompleto','inelegivel','lateralidade_recusada','erro_execucao') -cnotcontains $evt.classe) { continue }
                        $san=@{classe=$evt.classe}
                        if ($evt.classe -eq 'lateralidade_recusada' -and $evt.roi -cmatch '^(?:cochlea|eye|optic_nerve|inner_ear|parotid_gland|tmj|submandibular_gland|heart_ventricle)_(?:left|right)$') { $san.roi=$evt.roi }
                        $san
                    })
                    $sample.crops=@(foreach ($field in @($v.campos) | Select-Object -First 20) {
                        if ($null -eq $field) { continue }
                        $crop=@{}
                        foreach ($key in 'margem_mm','fracao','janelas','inferencia_s') {
                            $n=$field.$key
                            if (($n -is [ValueType]) -and $n -isnot [bool] -and $n -ge 0 -and $n -lt 1e9) { $crop[$key]=[double]$n }
                        }
                        foreach ($key in 'localizador_omitido','guarda','vazia','repeticao') {
                            if ($field.$key -is [bool]) { $crop[$key]=$field.$key }
                        }
                        if (@('x','y','z') -ccontains $field.face_eixo) { $crop.face_eixo=$field.face_eixo }
                        $id=$field.face_rotulo
                        if (($id -is [int] -or $id -is [long]) -and $id -gt 0 -and $id -le 65535) {
                            $crop.face_rotulo=[int]$id
                        }
                        if ($field.zyx -is [array] -and $field.zyx.Count -eq 3) {
                            $dim=@(foreach ($par in $field.zyx) {
                                if ($par -isnot [array] -or $par.Count -ne 2) { continue }
                                $a=$par[0]; $b=$par[1]
                                if (($a -is [int] -or $a -is [long]) -and ($b -is [int] -or $b -is [long]) -and
                                    $a -ge 0 -and $b -gt $a -and $b -le 65535) { [int]($b - $a) }
                            })
                            if ($dim.Count -eq 3) { $crop.dimensoes_zyx=$dim }
                        }
                        $crop
                    })
                    $sample
                })
            foreach ($key in 'oar','full') {
                $n=$record.entrega_s.$key
                if (($n -is [ValueType]) -and $n -isnot [bool] -and $n -ge 0 -and $n -lt 1e9) { $row["${key}_ready_s"]=[double]$n }
            }
        }
        if ($parts.Count -or $null -ne $peak -or $row.Contains('tasks')) { $row }
    }
}

function Get-OpeningSamples {
    try {
        $list = @(Get-PerformanceFiles 'abertura-*.json')
        foreach ($file in $list) {
            $record = Read-Object $file.FullName
            if ($record.schema -cne 'local-suite.abertura/1') { continue }
            $sample = [ordered]@{}
            foreach ($k in 'clique','janela_aberta','painel_pronto','selecao_aceita','primeira_imagem','motor_apto') {
                $value=Get-CountValue $record.marcos_ms.$k
                if ($null -ne $value) { $sample[$k]=$value }
            }
            if ($sample.Count) { $sample }
        }
    } catch {}
}

function Get-ClickStats {
    $statistics = [ordered]@{samples=0; requested=0; edge_contacts=0; groups=@()}
    $file = Get-PerformanceFiles 'click-ai.json' 1
    if (!$file) { return $statistics }
    $doc = Read-Object $file.FullName
    if ($doc.schema -cne 'local-suite.click-stats/1') { return $statistics }
    $groups = [ordered]@{}
    foreach ($sample in @($doc.samples) | Select-Object -Last 64) {
        if ($sample.mode -isnot [string] -or $sample.mode -cnotin 'queue','single' -or
            $sample.device -isnot [string] -or $sample.device -cnotin 'cpu','gpu','unknown') { continue }
        $ms = Get-CountValue $sample.ms
        $count = Get-CountValue $sample.requested
        $contacts = Get-CountValue $sample.edge_contacts
        if ($null -eq $ms -or $ms -gt 86400000 -or !$count -or $count -gt 512 -or
            $null -eq $contacts -or $contacts -gt $count) { continue }
        $key = $sample.mode + '_' + $sample.device
        if (!$groups.Contains($key)) {
            $groups[$key] = [ordered]@{mode=$sample.mode;device=$sample.device;times=@();requested=0;edge_contacts=0}
        }
        $group = $groups[$key]
        $group.times += $ms
        $group.requested += $count
        $group.edge_contacts += $contacts
        $statistics.samples++
        $statistics.requested += $count
        $statistics.edge_contacts += $contacts
    }
    foreach ($group in $groups.Values) {
        $times = @($group.times | Sort-Object)
        $statistics.groups += [ordered]@{mode=$group.mode;device=$group.device;samples=$times.Count;
            requested=$group.requested;edge_contacts=$group.edge_contacts;
            p50_ms=$times[[int][Math]::Ceiling(.5*$times.Count)-1];p95_ms=$times[[int][Math]::Ceiling(.95*$times.Count)-1]}
    }
    return $statistics
}


function Get-FeedbackSummary {
    $state = [ordered]@{automatic_enabled=$null; external_enabled=$null;
        local_history_present=(Test-PlainPath (Join-Path $InstallRoot 'registro\feedback-v1.sqlite3')); last_30_days=$null}
    $body = Read-BoundedText (Join-Path $InstallRoot 'radai_watcher.config') 1048576
    if ($null -ne $body -and ![IO.File]::Exists((Join-Path $InstallRoot '.suite-config-pendente.json'))) {
        $external=$false; $scope=$false
        foreach ($line in ($body -split '\r?\n')) {
            if ($line -cmatch '^\s*ENVIO_EXTERNO\s*=(.*)$') {
                $external=($Matches[1].Split('#')[0].Trim().Trim('"') -ceq '1')
            } elseif ($line -cmatch '^\s*RELATOS_FALHA_ESCOPO\s*=(.*)$') {
                $scope=($Matches[1].Trim() -cmatch '^1:[a-f0-9]{32}$')
            }
        }
        $state.external_enabled=$external
        $state.automatic_enabled=$external -and $scope -and !(Test-PlainPath (Join-Path $InstallRoot 'radai_registro.py'))
    }
    if ($state.local_history_present -and $env:LS_DIAG_FEEDBACK_COUNTS -cmatch '\A([0-9]{1,9}):([0-9]{1,9})\z') {
        $state.last_30_days=[ordered]@{receiver_confirmed=[int]$Matches[1]; unconfirmed=[int]$Matches[2]}
    }
    return $state
}

function Get-ForgeSummary {
    $root = Join-Path $InstallRoot 'forge\web'
    $html = Read-BoundedText (Join-Path $root 'index.html') 32768
    $missing = @()
    $unlinked = @()
    foreach ($file in 'forge.css','portal.css','validacao.js','portal.js','forja.js','forge.js') {
        if (!(Test-PlainPath (Join-Path $root $file))) { $missing += $file }
        $pattern = '(?:src|href)\s*=\s*["''](?:\./)?' + [regex]::Escape($file) + '(?:\?[^"'']*)?["'']'
        if ($html -notmatch $pattern) { $unlinked += $file }
    }
    $status = if (!$html) {'index_unavailable'} elseif ($missing.Count) {'missing_assets'}
              elseif ($unlinked.Count) {'stale_index'} else {'ready'}
    return [ordered]@{portal=$status;missing=$missing;unlinked=$unlinked}
}

function Get-FailureCategory($row, $details) {
    if ($row.interrompido -eq $true -or $details.resultado.interrompido -eq $true) { return 'interrupted' }
    $reason = [string]$row.erro + ' ' + [string]$details.resultado.erro
    if ($reason.Length -gt 4096) { $reason=$reason.Substring(0,4096) }
    switch -Regex ($reason) {
        'cuda(?: error:)? out of memory|torch\.cuda\.OutOfMemoryError|cuda oom' { return 'gpu_memory' }
        'WinError 112\b|Errno 28\b|ENOSPC|no space left|TemporarioCurto' { return 'disk' }
        'WinError 5\b|Errno 13\b|access denied|acesso negado|PermissionError|DestinoSemEscrita' { return 'permissions' }
        'MemoryError|WinError (8|14|1455)\b|Errno 12\b|bad_alloc|unable to allocate|out of memory|cannot allocate memory|commit limit|paging file' { return 'memory' }
        'timeout|tempo limite|TaskTravada' { return 'timeout' }
        'pacote_incompleto|PesoIncompleto|missing_weights|modelo ausente' { return 'model' }
        'InvalidDicomError|Invalid value for VR DS|not present for creating 3D Image' { return 'input' }
        'O CONJUNTO ENTREGUE NAO SAIU' { return 'delivery' }
    }
    return 'unknown'
}

function Get-Incidents {
    $r = [ordered]@{sources_read=0; records_sampled=0; recorded_success=0; recorded_failure=0; case_logs_read=0;
        age_bands=[ordered]@{}; records_with_task_failures=0
        current_version=[ordered]@{success=0;failure=0;unknown_version=0}
        failure_categories=[ordered]@{interrupted=0;gpu_memory=0;disk=0;permissions=0;memory=0;timeout=0;model=0;input=0;delivery=0;unknown=0}
        performance_logs=(New-Object 'Collections.Generic.List[object]');
        oom_lines_by_source=[ordered]@{station_log=0;case_log=0;case_result=0;index_error=0}; oom_family_unknown=0; oom_stage_unknown=0;
        sampled_local_day=[ordered]@{day=$now.ToLocalTime().ToString('yyyy-MM-dd'); dated_attempts=0;
            success=0;failure=0;ct_success=0;ct_failure=0;unknown_modality=0;undated_index_rows=0;
            bounded=$false;index_available=$false};
        max_refused_allocation_mib=$null; oom_lines_by_family=[ordered]@{aorta_great_arteries=0;skin=0;chest_wall_ribs=0;bowel=0;cardiac=0;iliac=0;lung=0;cervical=0};
        oom_lines_by_stage=[ordered]@{smoothing=0;construction=0;cropping=0;finishing=0;single_contour=0;delivery=0};
        matches=[ordered]@{allocation=0;gpu_memory=0;disk_full=0;access_denied=0;
        invalid_dicom=0;missing_referenced_image=0;invalid_decimal=0;upload_size=0;download_failed=0;install_failed=0;delivery_failed=0}}
    foreach ($band in 'today','previous_6_days','days_7_to_29','older','unknown','future') {
        $r.age_bands[$band]=[ordered]@{success=0;failure=0}
    }
    foreach ($leaf in 'INSTALL_LOG.txt','radai_atualizar.log','radai_lancador.log','preparar_log.txt','radai_vigia.log','calibracao\radai_vigia.log','_instalacao\configurar_ambiente_log.txt') {
        $text = Read-BoundedText (Join-Path $InstallRoot $leaf) 262144 -Tail
        if ($null -ne $text) {
            $r.sources_read++; Add-Signals $r $text 'station_log'
            Add-PerformanceLog $r 'station' $text
        }
    }
    $indexPath = Join-Path $InstallRoot 'registro\indice.jsonl'
    $index = Read-BoundedText $indexPath 1048576 -Tail
    $day = $r.sampled_local_day
    $day.index_available = $null -ne $index
    if ($day.index_available) {
        try { $day.bounded = [IO.FileInfo]::new($indexPath).Length -gt 1048576 } catch { $day.bounded = $true }
    }
    if (!$index) { return $r }
    $lines = @($index.TrimEnd([char]13,[char]10) -split '\r?\n')
    if ($lines.Count -gt 512) { $lines = $lines[-512..-1]; $day.bounded = $true }
    [array]::Reverse($lines)
    $cases = @{}
    $orderedRows = [Collections.Generic.List[object]]::new()
    foreach ($line in $lines) {
        if ($clock.Elapsed.TotalSeconds -ge 38) { $day.bounded = $true; break }
        if ($line.Length -gt 8192) { $day.bounded = $true; continue }
        try { $row = ConvertFrom-Json -InputObject $line } catch { $day.bounded = $true; continue }
        if ($row.ok -isnot [bool]) { $day.bounded = $true; continue }
        $case = $row.pasta
        $valid = $case -is [string] -and $case -cmatch '\A\d{4}-\d\d-\d\d_\d{6}_(?:[a-f0-9]{8}|semuid00)(?:_\d{1,3})?\z'
        if ($valid) {
            if ($cases.ContainsKey($case)) { continue }
            $cases[$case] = $true
        }
        $r.records_sampled++
        if ($row.ok) { $r.recorded_success++ } else { $r.recorded_failure++ }
        $outcome = if ($row.ok) { 'success' } else { 'failure' }
        if ((Get-CountValue $row.tasks_falharam) -gt 0) { $r.records_with_task_failures++ }
        $recordVersion = Get-VersionValue $row.app
        if (!$recordVersion -or !$version) { $r.current_version.unknown_version++ }
        elseif ($recordVersion -ceq $version) { $r.current_version[$outcome]++ }
        $band='unknown'
        $stamp = [DateTimeOffset]::MinValue
        if ($row.quando -is [string] -and [DateTimeOffset]::TryParseExact($row.quando, 'yyyy-MM-ddTHH:mm:sszzz',
            [Globalization.CultureInfo]::InvariantCulture,[Globalization.DateTimeStyles]::None,[ref]$stamp)) {
            $days = ($now.ToLocalTime().Date - $stamp.LocalDateTime.Date).Days
            $band = if ($days -lt 0) {'future'} elseif ($days -eq 0) {'today'} elseif ($days -lt 7) {'previous_6_days'}
                    elseif ($days -lt 30) {'days_7_to_29'} else {'older'}
        } else { $day.undated_index_rows++ }
        $r.age_bands[$band][$outcome]++
        $today=$band -eq 'today'
        if ($today) {
            $day.dated_attempts++
            if ($row.ok) { $day.success++ } else { $day.failure++ }
            $day.unknown_modality++
        }
        $orderedRows.Add([pscustomobject]@{index=$row;valid=$valid;today=$today})
    }
    $detailsRead = 0
    foreach ($entry in @($orderedRows | Where-Object { !$_.index.ok }) + @($orderedRows | Where-Object { $_.index.ok })) {
        $row = $entry.index
        if (!$entry.valid -or $clock.Elapsed.TotalSeconds -ge 38) {
            if (!$row.ok) { $r.failure_categories[(Get-FailureCategory $row $null)]++ }
            if ($clock.Elapsed.TotalSeconds -ge 38) { $day.bounded = $true }
            Add-Signals $r ([string]$row.erro) 'index_error'
            continue
        }
        $folder = Join-Path $InstallRoot ('registro\casos\' + $row.pasta)
        $details = $null
        if ((!$row.ok -or $entry.today) -and $detailsRead -lt 128) {
            $detailsRead++
            try {
                $raw = Read-BoundedText (Join-Path $folder 'caso.json') 1048576
                if ($raw) { $details = ConvertFrom-Json -InputObject $raw }
            } catch {}
        }
        if (!$row.ok) { $r.failure_categories[(Get-FailureCategory $row $details)]++ }
        if ($entry.today -and $details.serie.modalidade_origem -eq 'dicom' -and $details.serie.modalidade -match '^[a-z]{2,4}$') {
            $day.unknown_modality--
            if ($details.serie.modalidade -eq 'CT') {
                if ($row.ok) { $day.ct_success++ } else { $day.ct_failure++ }
            }
        }
        $caseLog = $null
        if ($r.case_logs_read -lt 12) {
            $caseLog = Read-BoundedText (Join-Path $folder 'log.txt') 262144 -Tail
        }
        if ($null -ne $caseLog) {
            $r.case_logs_read++; Add-Signals $r $caseLog 'case_log'
            Add-PerformanceLog $r 'case' $caseLog
        }
        $detailError = [string]$details.resultado.erro
        $indexError = [string]$row.erro
        if ($detailError -and (!$caseLog -or !$caseLog.Contains($detailError))) {
            Add-Signals $r $detailError 'case_result'
        } elseif (!$detailError -and $indexError -and (!$caseLog -or !$caseLog.Contains($indexError))) {
            Add-Signals $r $indexError 'index_error'
        }
    }
    return $r
}

try {
    if (!$InstallRoot -and !$Quiet) {
        Add-Type -AssemblyName System.Windows.Forms
        $folder = New-Object Windows.Forms.FolderBrowserDialog
        try {
            $folder.Description = 'Escolha a pasta de instalação da Local Suite (onde está entrega.txt).'
            $folder.ShowNewFolderButton = $false
            if ($folder.ShowDialog() -ne [Windows.Forms.DialogResult]::OK) { exit 4 }
            $InstallRoot = $folder.SelectedPath
        } finally { $folder.Dispose() }
    }
    if (!$InstallRoot -or !(Test-PlainPath $InstallRoot)) { throw 'root' }
    $InstallRoot = [IO.Path]::GetFullPath($InstallRoot)
    $release = Read-BoundedText (Join-Path $InstallRoot 'entrega.txt') 32768
    if ($release -notmatch '(?m)^PROJETO=LOCAL_SUITE\r?$') { throw 'root' }
} catch {
    Show-Message 'Escolha a pasta de instalação da Local Suite que contém entrega.txt.'
    exit 2
}

$partial = $null
$ownsStaging = $false
try {
    if (!$OutputDir) {
        $prop = '{374DE290-123F-4565-9164-39C4925E467B}'
        try {
            $custom = (Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders').$prop
            if ($custom) { $OutputDir = [Environment]::ExpandEnvironmentVariables($custom) }
        } catch {}
        if (!$OutputDir) { $OutputDir = Join-Path ([Environment]::GetFolderPath('UserProfile')) 'Downloads' }
    }
    $OutputDir = [IO.Path]::GetFullPath($OutputDir)
    # GUARDA: o Windows pode redirecionar Downloads. O destino recebe apenas o ZIP de nome único.
    [void][IO.Directory]::CreateDirectory($OutputDir)
    $version = $null
    $minimum = $null
    if ($release -match '(?m)^VERSAO=([^\r\n]+)\r?$') { $version = Get-VersionValue $Matches[1] }
    if ($release -match '(?m)^BUNDLE_MINIMO=([^\r\n]+)\r?$') { $minimum = Get-VersionValue $Matches[1] }
    $python = Join-Path $InstallRoot 'python\python.exe'
    $pythonVersion = $null
    if (Test-PlainPath $python) {
        try { $pythonVersion = Get-VersionValue ([Diagnostics.FileVersionInfo]::GetVersionInfo($python).ProductVersion) } catch {}
    }
    $files = [ordered]@{}
    foreach ($leaf in 'engine.py','radai_web.py','radai_dicom.py','radai_plugin_seeds.py','radai_plugins.py','radai_records.py','radai_neuro_install.py','_requisitos.json') {
        $files[$leaf] = Test-PlainPath (Join-Path $InstallRoot $leaf)
    }
    $catalog = $null
    $weights = Join-Path $InstallRoot 'ts_weights'
    if (Test-PlainPath $weights) {
        try { $catalog = @([IO.Directory]::EnumerateDirectories($weights,'Dataset*') | Select-Object -First 513).Count } catch {}
    }
    $now = [datetime]::UtcNow
    $report = [ordered]@{
        schema='local-suite.station-diagnostics/2'; captured_utc=$now.ToString('yyyy-MM-ddTHH:mm:ssZ');
        os=[ordered]@{windows_build=[Environment]::OSVersion.Version.Build; os_64bit=[Environment]::Is64BitOperatingSystem;
            collector_64bit=[Environment]::Is64BitProcess; logical_processors=[Environment]::ProcessorCount;
            powershell_major=$PSVersionTable.PSVersion.Major; powershell_minor=$PSVersionTable.PSVersion.Minor};
        memory=(Get-MemorySnapshot); pagefile=(Get-PageFiles); resource_exhaustion_events=(Get-ExhaustionEvents);
        disk=(Get-Drives); graphics=(Get-Graphics); suite_processes=(Get-Workers);
        installation=[ordered]@{suite_version=$version; minimum_bundle=$minimum; installed_bundle=(Get-BundleVersion); python_binary_version=$pythonVersion;
            files=$files; ts_dataset_directory_count=$catalog; packages=(Get-Packages);
            forge=(Get-ForgeSummary); neuro=(Get-Plugin 'NEURO RT')};
        feedback=(Get-FeedbackSummary); click_ai=(Get-ClickStats)
        incident_signals=(Get-Incidents); engine_phase_history=(Get-EngineHistory)
        opening_samples_ms=@(Get-OpeningSamples); delivery_samples=@(Get-DeliverySamples)
    }
    $json = ConvertTo-Json -InputObject $report -Depth 8
    $leaf = 'LocalSuite-Diagnostico-' + $now.ToString('yyyyMMddTHHmmssZ') + '-' + [guid]::NewGuid().ToString('N').Substring(0,8) + '.zip'
    $target = Join-Path $OutputDir $leaf
    $partial = $target + '.part'
    Add-Type -AssemblyName System.IO.Compression
    $stream = [IO.File]::Open($partial, 'CreateNew', 'Write', 'None')
    $ownsStaging = $true
    try {
        $zip = [IO.Compression.ZipArchive]::new($stream, 'Create', $true)
        try {
            $member = $zip.CreateEntry('diagnostico.json')
            $write = $member.Open()
            try { $bytes = $utf8.GetBytes($json); $write.Write($bytes, 0, $bytes.Length) } finally { $write.Dispose() }
        } finally { $zip.Dispose() }
        $stream.Flush($true)
    } finally { $stream.Dispose() }
    [IO.File]::Move($partial, $target)
    $ownsStaging = $false
} catch {
    Show-Message 'Não foi possível gravar o diagnóstico. Confira o espaço e o acesso à pasta Downloads.'
    exit 3
} finally {
    if ($ownsStaging -and $partial) { try { [IO.File]::Delete($partial) } catch {} }
}
if ($Quiet) { [Console]::Out.WriteLine($leaf) }
else { Show-Message ('Diagnóstico salvo em Downloads.' + [Environment]::NewLine + $leaf) }
exit 0
