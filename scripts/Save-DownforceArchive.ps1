# Explicit manual intake only. This script never removes originals or schedules work.
[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][string]$Source,
    [Parameter(Mandatory)][string]$ProjectFolder,
    [switch]$ManualBackup,
    [string]$FFmpeg='ffmpeg.exe'
)
$ErrorActionPreference='Stop'
Import-Module "$PSScriptRoot\DownforceArchive.psm1" -Force
Assert-DownforceArchive
$from=Get-Item -LiteralPath (Resolve-DownforceRuntime $Source) -Force
$prefix='Downforce'
if ($ManualBackup) { $prefix+='\output\Backups' }
$prefix+="\$ProjectFolder"
if ($from.PSIsContainer) {
    $items=Get-ChildItem -LiteralPath $from.FullName -Recurse -Force
    if ($items | Where-Object {$_.Attributes -band [IO.FileAttributes]::ReparsePoint}) {throw 'Choose a source tree without links.'}
    $files=@($items | Where-Object {!$_.PSIsContainer})
    $base=$from.Parent.FullName
} else {
    $files=@($from)
    $base=$from.DirectoryName
}
if (!$files.Count) { throw 'No source files.' }
$seen=@{}
$plans=foreach($file in $files) {
    $relative="$prefix\"+$file.FullName.Substring($base.TrimEnd('\').Length+1)
    $target=Get-DownforceArchivePath $relative
    if ($seen.ContainsKey($target) -or (Test-Path -LiteralPath $target)) {throw "Archive collision: $target"}
    $seen[$target]=$true
    [pscustomobject]@{Source=$file.FullName;Relative=$relative;Target=$target}
}
foreach($entry in $plans) {
    if ($PSCmdlet.ShouldProcess($entry.Target,'Copy and verify archive file')) {
        Copy-DownforceArchiveFile -Source $entry.Source -Relative $entry.Relative -FFmpeg $FFmpeg -Confirm:$false
    }
}
