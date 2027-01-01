# Replay one restored/local generation or one inventory subtree. Never touch a live series.
[CmdletBinding(DefaultParameterSetName='Runtime')]
param(
    [Parameter(Mandatory,ParameterSetName='Runtime')][string]$GenerationDirectory,
    [Parameter(Mandatory,ParameterSetName='Inventory')][string]$ArchivedGeneration,
    [ValidateSet('Verify','Proof','Preview','Film')][string]$Mode='Verify',
    [string]$Job=('Adelaide-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+[guid]::NewGuid().ToString('N').Substring(0,8)),
    [string]$GameDirectory,[string]$ReplayExecutable,
    [string]$FFmpeg='ffmpeg.exe',[string]$FFprobe='ffprobe.exe',
    [switch]$Resimulate,[switch]$Plan
)
$ErrorActionPreference='Stop'
Import-Module "$PSScriptRoot\DownforceArchive.psm1" -Force
$paths=Get-DownforceJob $Job
$types=@('json','tmp')
if ($Mode -ne 'Verify') { $types+='png' }
if ($Mode -in 'Preview','Film') { $types+=@('mkv','s32','txt','log') }
$planPaths=[ordered]@{}
foreach ($type in $types) {
    if (Test-Path -LiteralPath $paths.$type) {throw "Recording job already exists: $($paths.$type)"}
    $planPaths[$type]=$paths.$type
}
if ($ArchivedGeneration) {
    if ($ArchivedGeneration -notmatch '^Downforce\\output\\Adelaide 1989\\Neural grid\\.+\\Series\\Gen[0-9]+$') {
        throw 'Use the original project-relative Series\Gen<number> inventory path.'
    }
    if ($Plan) { [void](Get-DownforceInput $ArchivedGeneration) }
} else {
    $GenerationDirectory=Resolve-DownforceRuntime $GenerationDirectory
    if (![IO.File]::Exists("$GenerationDirectory\selection.json")) {throw 'Missing generation selection.json.'}
}
if ($Plan) { return [pscustomobject]$planPaths }
$game=Get-DownforceWindows $GameDirectory
if (!$ReplayExecutable) {
    $ReplayExecutable="$game\DOWNFORCE-Replay.exe"
    $isolated="$PSScriptRoot\..\build\archive-tools\DOWNFORCE-Replay.exe"
    if ((& $ReplayExecutable --help | Out-String) -notmatch '--archive-job' -and [IO.File]::Exists($isolated)) {
        $ReplayExecutable=$isolated
    }
}
if ((& $ReplayExecutable --help | Out-String) -notmatch '--archive-job') {
    throw 'A replay build with --archive-job support is required. Rebuild the native tools.'
}
$options=@('--assets',$game,'--archive-job',$Job,('--'+$Mode.ToLowerInvariant()))
if ($Mode -in 'Preview','Film') {
    $options+=@('--ffmpeg',(Get-Command $FFmpeg -CommandType Application).Source,
                '--ffprobe',(Get-Command $FFprobe -CommandType Application).Source)
}
if ($Resimulate) { $options+='--resimulate' }
if ($ArchivedGeneration) { $GenerationDirectory=Restore-DownforceInput $ArchivedGeneration }
& $ReplayExecutable @options --generation $GenerationDirectory
if ($LASTEXITCODE) {throw "Replay failed for $Job. Check K: and the selected generation. Partial jobs are never reused."}
[pscustomobject]$planPaths
