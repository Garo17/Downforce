# Shared by the source tools and the companion workspace. No archive writes on import.
Set-StrictMode -Version 3
$ErrorActionPreference = 'Stop'
$root = 'K:\Archive'
$types = @{}
$neural = 'Downforce\output\Adelaide 1989\Neural grid'
$runtime = 'E:\DOWNFORCE\ai-training'

function Assert-DownforceArchive {
    if (![IO.File]::Exists("$root\ARCHIVE_SPEC.md")) {
        throw "Archive unavailable at $root. Affected writes paused. No fallback drive will be used."
    }
}

function Assert-RelativeName([string]$Name) {
    if (!$Name -or $Name -match '[:*?"<>|\x00-\x1f]' -or [IO.Path]::IsPathRooted($Name)) {
        throw "Invalid relative name: $Name"
    }
    foreach ($part in ($Name -split '[\\/]')) {
        if (!$part -or $part -match '[. ]$|^(CON|AUX|PRN|NUL|COM[1-9]|LPT[1-9])(\.|$)') {
            throw "Unsafe path component in $Name"
        }
    }
}

function Assert-PlainPath([string]$Path) {
    for ($p=[IO.Path]::GetFullPath($Path); $p; $p=[IO.Path]::GetDirectoryName($p)) {
        if ((Test-Path -LiteralPath $p) -and ((Get-Item -Force -LiteralPath $p).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Refusing to traverse a link: $p"
        }
    }
}

function Resolve-DownforceRuntime([string]$Path) {
    if (!$Path) { throw 'An active working directory is required.' }
    $full = [IO.Path]::GetFullPath($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)).TrimEnd('\')
    if (!$full -or $full -match '^[a-z]:$' -or $full.StartsWith('\\')) {throw 'Choose a local working subfolder.'}
    if ($full -match '^K:[\\/]' -and ![IO.Directory]::Exists('K:\')) {throw 'K: unavailable. Writes paused.'}
    if (($full+'\').StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)) {
        throw 'Use an active working directory outside the archive. Restore archived inputs first.'
    }
    Assert-PlainPath $full
    $full
}

function Get-DownforceArchivePath {
    param([Parameter(Mandatory)][string]$Relative)
    Assert-DownforceArchive
    Assert-RelativeName $Relative
    $Relative = $Relative.Replace('/','\')
    if (!$Relative.StartsWith('Downforce\',[StringComparison]::OrdinalIgnoreCase)) {throw 'Expected a Downforce project path.'}
    if (!$types.Count) {
        foreach ($line in [IO.File]::ReadLines("$root\ARCHIVE_SPEC.md")) {
            if ($line -match '^- \*\*([a-zA-Z0-9]+)\*\*\s+([A-Z0-9, -]+)$') {
                $category=$Matches[1]
                foreach ($ext in ($Matches[2] -split ',\s*')) { $types[$ext]=$category }
            }
        }
        if ($types['ZIP'] -ne 'Archives' -or $types['WEBP'] -ne 'Images') {throw 'Archive mapping unavailable. Writes paused.'}
    }
    $extension = [IO.Path]::GetExtension($Relative).TrimStart('.').ToUpperInvariant()
    if ($extension -eq 'PPM') {
        $Relative=[IO.Path]::ChangeExtension($Relative,'.webp')
        $extension='WEBP'
    }
    $category = $types[$extension]
    if (!$category) { $category='Other' }
    if (!$extension) { $extension='No extension' }
    $dest = "$root\$category\$extension\$Relative"
    Assert-PlainPath $dest
    $dest
}

function Get-DownforceJob {
    param([Parameter(Mandatory)][string]$Job)
    if ($Job -notmatch '\A[a-zA-Z0-9 _-]{1,100}\z') {throw 'Invalid recording job name.'}
    Assert-RelativeName $Job
    $paths = [ordered]@{}
    foreach ($ext in 'mkv','mp4','s32','wav','png','webp','json','txt','log','tmp') {
        $paths[$ext] = [IO.Path]::GetDirectoryName((Get-DownforceArchivePath "Downforce\tmp\$Job\sample.$ext"))
    }
    [pscustomobject]$paths
}

function Get-DownforceInput {
    # Select only the requested file/subtree. A live or exceptional record requires manual review.
    param([Parameter(Mandatory)][string]$Original)
    Assert-DownforceArchive
    Assert-RelativeName $Original
    $Original=$Original.Replace('/','\')
    if (!$Original.StartsWith('Downforce\',[StringComparison]::OrdinalIgnoreCase)) {throw 'Expected a Downforce project path.'}
    $pattern='^"?' + [regex]::Escape($Original.Replace('"','""')) + '(?:\\|"?,)'
    $seen=@{}
    foreach ($name in 'Exceptions.csv','Inventory.csv') {
        $csv="$root\_Archive\$name"
        $header = Get-Content -LiteralPath $csv -Encoding UTF8 -TotalCount 1
        if (!$header -or $header -notmatch 'Original,Located at,Original bytes,') {throw "Unexpected archive index: $csv"}
        $lines = @(Select-String -LiteralPath $csv -Encoding UTF8 -Pattern $pattern | ForEach-Object {$_.Line})
        if (!$lines.Count) {continue}
        foreach ($row in (@($header)+$lines | ConvertFrom-Csv)) {
            $key=$row.Original
            if ($key -ne $Original -and !$key.StartsWith($Original+'\',[StringComparison]::OrdinalIgnoreCase)) {continue}
            if ($name -eq 'Exceptions.csv' -or $row.Result -ne 'Verified') {throw "Review archive exception for $key ($($row.Result)). No live data will be used."}
            Assert-RelativeName $key
            $located=$row.'Located at'
            Assert-RelativeName $located
            if ($located -notmatch '^[a-zA-Z0-9]+\\[^\\]+\\Downforce\\' -or $seen.ContainsKey($key)) {throw "Invalid or duplicate inventory record: $key"}
            $seen[$key]=$true
            $file="$root\$located"
            Assert-PlainPath $file
            if (![IO.File]::Exists($file) -or [IO.FileInfo]::new($file).Length -ne [long]$row.'Original bytes') {
                throw "Missing or changed archive input: $file"
            }
            [pscustomobject]@{Original=$key; Path=$file; Bytes=[long]$row.'Original bytes'}
        }
    }
    if (!$seen.Count) { throw "No verified inventory entry for $Original. Supply an explicit working path." }
}

function Restore-DownforceInput {
    param([Parameter(Mandatory)][string]$Original,[string]$Destination,[switch]$ReuseVerified)
    $entries=@(Get-DownforceInput $Original)
    if ($ReuseVerified) {
        if ($Destination) {throw 'The verified input cache uses its own directory.'}
        $Destination="$runtime\inputs\$Original"
    }
    if (!$Destination) { $Destination="$runtime\restored\$([guid]::NewGuid().ToString('N'))\$([IO.Path]::GetFileName($Original))" }
    $Destination=Resolve-DownforceRuntime $Destination
    if (!$ReuseVerified -and (Test-Path -LiteralPath $Destination)) {throw "Choose a new restore folder: $Destination"}
    foreach ($item in $entries) {
        if ($item.Original -eq $Original) {throw 'Expected a folder, not a single file.'}
        $target = $Destination + $item.Original.Substring($Original.Length)
        Assert-PlainPath $target
        if (!$ReuseVerified -or ![IO.File]::Exists($target)) {
            [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target))
            [IO.File]::Copy($item.Path,$target,$false)
        }
        if ([IO.FileInfo]::new($target).Length -ne $item.Bytes -or
            (Get-FileHash -LiteralPath $target).Hash -ne (Get-FileHash -LiteralPath $item.Path).Hash) {throw "Restore verification failed: $target"}
    }
    $Destination
}

function Get-DownforceWindows {
    param([string]$GameDirectory)
    if (!$GameDirectory) {
        $link = [IO.Path]::GetFullPath("$PSScriptRoot\..\Latest Build.lnk")
        if (![IO.File]::Exists($link)) {throw "Missing launcher: $link"}
        $GameDirectory=[IO.Path]::GetDirectoryName((New-Object -ComObject WScript.Shell).CreateShortcut($link).TargetPath)
    }
    Resolve-DownforceRuntime $GameDirectory
}

function Copy-DownforceArchiveFile {
    [CmdletBinding(SupportsShouldProcess)]
    param([Parameter(Mandatory)][string]$Source,[Parameter(Mandatory)][string]$Relative,[string]$FFmpeg='ffmpeg.exe')
    $file=Get-Item -LiteralPath $Source -Force
    if ($file.PSIsContainer -or [IO.Path]::GetFileName($Relative) -cne $file.Name) {throw 'Preserve the original filename.'}
    Assert-PlainPath $file.FullName
    $target=Get-DownforceArchivePath $Relative
    if (Test-Path -LiteralPath $target) {throw "Destination exists: $target"}
    if (!$PSCmdlet.ShouldProcess($target,'Archive and verify, retaining source')) {return}
    $parent=[IO.Path]::GetDirectoryName($target)
    [void][IO.Directory]::CreateDirectory($parent)
    $pending=Join-Path $parent ('.'+[guid]::NewGuid().ToString('N')+[IO.Path]::GetExtension($target))
    if ($file.Extension -ieq '.ppm') {
        & $FFmpeg -nostdin -hide_banner -loglevel error -xerror -n -i $file.FullName -frames:v 1 -c:v libwebp -quality 95 $pending
        if ($LASTEXITCODE -or ![IO.File]::Exists($pending)) {throw 'WebP conversion failed. Source retained.'}
        & $FFmpeg -nostdin -loglevel error -xerror -i $pending -frames:v 1 -f null -
        if ($LASTEXITCODE -or ![IO.FileInfo]::new($pending).Length) {throw 'WebP validation failed. Source retained.'}
    } else {
        [IO.File]::Copy($file.FullName,$pending,$false)
        if ((Get-FileHash -LiteralPath $pending).Hash -ne (Get-FileHash -LiteralPath $file.FullName).Hash) {throw "Verification failed: $pending"}
    }
    [IO.File]::Move($pending,$target)
    $target
}

function New-DownforceCapture {
    param([Parameter(Mandatory)][string]$Job)
    $path=[IO.Path]::GetDirectoryName((Get-DownforceArchivePath "Downforce\tmp\$Job\frame.png"))
    $temp=[IO.Path]::GetDirectoryName((Get-DownforceArchivePath "Downforce\tmp\$Job\scratch.tmp"))
    if ((Test-Path -LiteralPath $path) -or (Test-Path -LiteralPath $temp)) {
        throw "Capture job already exists. Supply a new run name: $Job"
    }
    [void][IO.Directory]::CreateDirectory($temp)
    $env:TEMP=$temp
    $env:TMP=$temp
    [void](New-Item -ItemType Directory -Path $path -ErrorAction Stop)
    $path
}

function Get-DownforceSeriesRoot {
    $path=if ($env:DOWNFORCE_SERIES_HOME) {$env:DOWNFORCE_SERIES_HOME} else {"$runtime\runs"}
    Resolve-DownforceRuntime $path
}

Export-ModuleMember -Function Assert-DownforceArchive,Get-DownforceArchivePath,Get-DownforceJob,Get-DownforceInput,Restore-DownforceInput,Resolve-DownforceRuntime,Get-DownforceWindows,Copy-DownforceArchiveFile,Get-DownforceSeriesRoot,New-DownforceCapture
