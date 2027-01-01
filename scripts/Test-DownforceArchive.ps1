# All writers operate on fresh fixtures. The real archive is never used.
param([string]$FFmpeg)
$ErrorActionPreference='Stop'
Set-StrictMode -Version 3
function Expect-Failure([scriptblock]$Action,[string]$Match) {
    try { & $Action | Out-Null } catch {
        if ($_.Exception.Message -notmatch $Match) {throw}
        return
    }
    throw "Expected failure matching: $Match"
}
function Check([bool]$Ok,[string]$Name) {if (!$Ok) { throw "Failed: $Name" }}
$test=Join-Path $PSScriptRoot ("..\build\archive-tests\"+[guid]::NewGuid().ToString('N'))
$test=[IO.Path]::GetFullPath($test)
$dir="$test\github\Downforce\scripts"
$fixture="$test\Archive"
$work="$test\DOWNFORCE"
foreach($p in $dir,$work,"$fixture\_Archive","$test\inputs\Series\Gen42") {[void][IO.Directory]::CreateDirectory($p)}
foreach($name in 'DownforceArchive.psm1','Record-DownforceReplay.ps1','Save-DownforceArchive.ps1'){
    $src=[IO.File]::ReadAllText("$PSScriptRoot\$name")
    if ($name.EndsWith('.psm1')) {
        $src=$src.Replace("'K:\Archive'","'$fixture'").Replace("'E:\DOWNFORCE\ai-training'","'$work\ai-training'")
        Check ($src.Contains("'$fixture'")) 'fixture injection'
    }
    [IO.File]::WriteAllText("$dir\$name",$src)
}
@'
- **Archives**  7Z, ZIP
- **Images**  JPG, PNG, WEBP
- **Audio**  S32, WAV
- **Video**  MKV, MP4
- **Documents**  TXT, MD
- **Data**  CSV, JSON, LOG, NPZ, TMP
'@ | Set-Content -LiteralPath "$fixture\ARCHIVE_SPEC.md" -Encoding utf8
Import-Module "$dir\DownforceArchive.psm1" -Force
$header='Original,Located at,Original bytes,Original modified ns,Result'
$header | Set-Content "$fixture\_Archive\Exceptions.csv"
$header | Set-Content "$fixture\_Archive\Inventory.csv"
$original='Downforce\output\Adelaide 1989\Neural grid\A, B\Series\Gen42'
foreach ($name in 'selection.json','GRID\actor.npz','Mixed\actor.npz','GRID\lineage.json') {
    $key="$original\$name"
    $target=Get-DownforceArchivePath $key
    Check ($target.StartsWith("$fixture\")) 'isolated root'
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target))
    [IO.File]::WriteAllText($target,'{}')
    $located=$target.Substring($fixture.Length+1)
    ('"{0}","{1}",2,1,Verified' -f $key,$located) | Add-Content "$fixture\_Archive\Inventory.csv"
}
$restore=Restore-DownforceInput $original "$test\restored"
Check ([IO.File]::Exists("$restore\GRID\actor.npz") -and [IO.File]::Exists("$restore\selection.json")) 'mixed restore'
Expect-Failure {Restore-DownforceInput $original $restore} 'new restore'
$cached=Restore-DownforceInput $original -ReuseVerified
Check ((Restore-DownforceInput $original -ReuseVerified) -eq $cached) 'cache reuse'
[IO.File]::WriteAllText("$cached\selection.json",'[]')
Expect-Failure { Restore-DownforceInput $original -ReuseVerified } 'verification failed'
Check ([IO.File]::ReadAllText("$cached\selection.json") -eq '[]') 'cache mismatch preserves files'
Check ((Get-DownforceArchivePath 'Downforce\test\Camera.MP4') -ceq "$fixture\Video\MP4\Downforce\test\Camera.MP4") 'MP4'
Check ((Get-DownforceArchivePath 'Downforce\test\audio.wav') -ceq "$fixture\Audio\WAV\Downforce\test\audio.wav") 'WAV'
$oldTemp=$env:TEMP
$oldTmp=$env:TMP
try {
    $shot=New-DownforceCapture 'check\round-01'
    Check ($shot -eq "$fixture\Images\PNG\Downforce\tmp\check\round-01") 'frame folder'
    Check ($env:TMP -eq "$fixture\Data\TMP\Downforce\tmp\check\round-01") 'capture temp'
    Expect-Failure {New-DownforceCapture 'check\round-01'} 'already exists'
} finally {
    $env:TMP=$oldTmp
    $env:TEMP=$oldTemp
}
Expect-Failure {Resolve-DownforceRuntime "$fixture\Downforce\output"} 'outside the archive'
Expect-Failure {Get-DownforceArchivePath 'Downforce\..\evil.zip'} 'Unsafe'
Expect-Failure {Get-DownforceArchivePath 'Downforce\file:stream'} 'Invalid'
Expect-Failure {Get-DownforceJob '..\bad'} 'Invalid'
Expect-Failure {Get-DownforceInput 'Downforce\other'} 'No verified'
$job=& "$dir\Record-DownforceReplay.ps1" -ArchivedGeneration $original -Mode Preview -Job 'Test race' -Plan
foreach($type in 'Video\MKV','Images\PNG','Data\JSON','Audio\S32','Data\TMP','Data\LOG','Documents\TXT'){
    $ext=$type.Split('\')[-1]
    Check ($job.$ext -ceq "$fixture\$type\Downforce\tmp\Test race") "routing $type"
    Check (!(Test-Path -LiteralPath $job.$ext)) 'plan is read-only'
}
[void][IO.Directory]::CreateDirectory($job.s32)
Expect-Failure { & "$dir\Record-DownforceReplay.ps1" -GenerationDirectory $restore -Mode Preview -Job 'Test race' -Plan } 'already exists'
('"{0}","{1}",2,1,Live snapshot updated' -f $key,$located) | Add-Content "$fixture\_Archive\Exceptions.csv"
Expect-Failure {Get-DownforceInput $original} 'exception'
[IO.File]::WriteAllText("$test\inputs\Case.ZiP",'backup')
[IO.File]::WriteAllText("$test\inputs\Series\Gen42\Notes.txt",'data')
$save="$dir\Save-DownforceArchive.ps1"
& $save -Source "$test\inputs" -ProjectFolder 'Manual' -ManualBackup -WhatIf
Check (!(Test-Path "$fixture\Archives")) 'backup plan'
& $save -Source "$test\inputs" -ProjectFolder 'Manual' -ManualBackup | Out-Null
Check ([IO.File]::ReadAllText("$fixture\Archives\ZIP\Downforce\output\Backups\Manual\inputs\Case.ZiP") -eq 'backup') 'case and manual hierarchy'
Check ([IO.File]::Exists("$fixture\Documents\TXT\Downforce\output\Backups\Manual\inputs\Series\Gen42\Notes.txt")) 'subfolders'
Expect-Failure { & $save -Source "$test\inputs" -ProjectFolder 'Manual' -ManualBackup } 'collision'
Check ([IO.File]::Exists("$test\inputs\Case.ZiP")) 'source retained'
Check ((Get-DownforceArchivePath 'Downforce\test\Shot.PPM') -ceq "$fixture\Images\WEBP\Downforce\test\Shot.webp") 'PPM routing'
if ($FFmpeg) {
    [IO.File]::WriteAllBytes("$test\Shot.PPM",([Text.Encoding]::ASCII.GetBytes("P6"+[char]10+"1 1"+[char]10+"255"+[char]10)+[byte[]](20,80,100)))
    & $save -Source "$test\Shot.PPM" -ProjectFolder 'test' -FFmpeg $FFmpeg | Out-Null
    Check ([IO.File]::Exists("$test\Shot.PPM") -and [IO.File]::Exists("$fixture\Images\WEBP\Downforce\test\Shot.webp")) 'WebP decode and retention'
}
[IO.File]::Move("$fixture\ARCHIVE_SPEC.md","$test\offline.md")
Expect-Failure {Get-DownforceJob 'Offline'} 'unavailable'
Expect-Failure {& $save -Source "$test\inputs" -ProjectFolder 'Offline'} 'unavailable'
Expect-Failure {& "$dir\Record-DownforceReplay.ps1" -GenerationDirectory $restore -Plan} 'unavailable'
"Archive fixtures passed in $test"
