param(
    [Parameter(Mandatory = $true)][string]$Video,
    [Parameter(Mandatory = $true)][string]$OutDir,
    [double]$Every = 4,
    [string]$Times = "",
    [int]$Width = 1280
)
# Extract frames with the Windows media editing API (no external decoder).
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Editing.MediaComposition, Windows.Media.Editing, ContentType = WindowsRuntime]
$null = [Windows.Media.Editing.MediaClip, Windows.Media.Editing, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.ImageStream, Windows.Graphics, ContentType = WindowsRuntime]

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-WinRt($operation, [Type]$resultType) {
    $task = $asTaskGeneric.MakeGenericMethod($resultType).Invoke($null, @($operation))
    $null = $task.Wait(-1)
    return $task.Result
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$file = Wait-WinRt ([Windows.Storage.StorageFile]::GetFileFromPathAsync((Resolve-Path $Video).Path)) ([Windows.Storage.StorageFile])
$clip = Wait-WinRt ([Windows.Media.Editing.MediaClip]::CreateFromFileAsync($file)) ([Windows.Media.Editing.MediaClip])
$composition = New-Object Windows.Media.Editing.MediaComposition
$clipList = [System.Collections.Generic.ICollection[Windows.Media.Editing.MediaClip]]
$null = $clipList.GetMethod("Add").Invoke($composition.Clips, @($clip))
$duration = $clip.OriginalDuration.TotalSeconds
Write-Output ("{0} duration={1:N1}s" -f (Split-Path $Video -Leaf), $duration)

if ($Times) { $points = $Times.Split(",") | ForEach-Object { [double]$_ } }
else { $points = @(); for ($t = 0; $t -lt $duration; $t += $Every) { $points += $t } }

$stem = [System.IO.Path]::GetFileNameWithoutExtension($Video)
foreach ($t in $points) {
    $stream = Wait-WinRt ($composition.GetThumbnailAsync([TimeSpan]::FromSeconds($t), $Width, 0,
            [Windows.Media.Editing.VideoFramePrecision]::NearestFrame)) ([Windows.Graphics.Imaging.ImageStream])
    $source = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream)
    $target = Join-Path $OutDir ("{0}_{1:000.0}s.jpg" -f $stem, $t)
    $output = [System.IO.File]::Create($target)
    $source.CopyTo($output)
    $output.Close(); $source.Close()
}
Write-Output ("wrote {0} frames" -f $points.Count)
