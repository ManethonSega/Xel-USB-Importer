# Disposable Windows virtual disk boundary trial. Never accepts a disk number,
# device path or existing file. Run only on GitHub's hosted Windows lab.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
    throw 'This trial runs on the hosted disposable Windows lab only.'
}
$root = Join-Path $env:RUNNER_TEMP ("xel-vhd-" + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $root | Out-Null
$image = Join-Path $root 'generated.vhdx'
if (Test-Path -LiteralPath $image) { throw 'Generated file already exists' }
$size = 128MB
function Assert-XelLabDisk {
    $association = Get-DiskImage -ImagePath $image
    if (-not $association.Attached -or $association.ImagePath -ne $image) { throw 'Lab association mismatch' }
    $disks = @($association | Get-Disk)
    if ($disks.Count -ne 1) { throw 'Ambiguous VHD association' }
    $d = $disks[0]
    if ($d.IsSystem -or $d.IsBoot -or $d.Size -ne $size -or
        (([string]$d.BusType) -replace ' ','') -ne 'FileBackedVirtual') { throw 'Disk is not the generated virtual disk' }
    return $d
}
function Invoke-XelDiskPart([string[]]$Commands) {
    $script = Join-Path $root ('diskpart-' + [Guid]::NewGuid().ToString('N') + '.txt')
    [IO.File]::WriteAllLines($script, $Commands, [Text.Encoding]::ASCII)
    & "$env:SystemRoot\System32\diskpart.exe" /s $script
    if ($LASTEXITCODE -ne 0) { throw 'DiskPart rejected the generated virtual disk action' }
}
try {
    Invoke-XelDiskPart @("create vdisk file=`"$image`" maximum=128 type=expandable",
                         "select vdisk file=`"$image`"", "attach vdisk")
    $disk = Assert-XelLabDisk
    $disk | Initialize-Disk -PartitionStyle GPT -ErrorAction Stop
    $disk = Assert-XelLabDisk
    $partition = $disk | New-Partition -UseMaximumSize -AssignDriveLetter
    if ($partition.DiskNumber -ne (Assert-XelLabDisk).Number) { throw 'Partition association changed' }
    $null = $partition | Format-Volume -FileSystem NTFS -NewFileSystemLabel XEL_LAB -Confirm:$false
    $partition = Get-Partition -DiskNumber (Assert-XelLabDisk).Number -PartitionNumber $partition.PartitionNumber
    $volumePath = @($partition.AccessPaths | Where-Object { $_ -match '^\\\\\?\\Volume\{[0-9a-fA-F-]+\}\\$' })
    if ($volumePath.Count -ne 1) { throw 'Unique volume GUID path required' }
    $marker = $volumePath[0] + 'known.txt'
    [IO.File]::WriteAllBytes($marker,[Text.Encoding]::ASCII.GetBytes('Xel disposable marker'))
    $before = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([IO.File]::ReadAllBytes($marker)))
    $lost = $volumePath[0] + 'lost.txt'
    $lostBytes = [Text.Encoding]::ASCII.GetBytes('Xel deleted candidate on generated Windows disk')
    $lostStream = [IO.File]::Open($lost,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::Read)
    try { $lostStream.Write($lostBytes,0,$lostBytes.Length); $lostStream.Flush($true) }
    finally { $lostStream.Dispose() }
    if ([Convert]::ToHexString([IO.File]::ReadAllBytes($lost)) -ne [Convert]::ToHexString($lostBytes)) { throw 'Deleted-file fixture not persisted' }
    [IO.File]::Delete($lost)
    if ([IO.File]::Exists($lost)) { throw 'Generated file was not deleted' }
    $disk = Assert-XelLabDisk
    if ($disk.IsReadOnly) { throw 'Expected initial writable generated VHD' }
    # This is the intended Windows post-mount mechanism, bound exclusively
    # to the generated disk object. No writable source is accepted by Xel.
    python -m deployment.desktop.lab_read $disk.Number $disk.Size --protect
    if ($LASTEXITCODE -ne 0) { throw "Native protective attribute operation failed" }
    $protected = Assert-XelLabDisk
    if (-not $protected.IsReadOnly) { throw 'Disk did not report read-only' }
    $recheck = Get-Partition -DiskNumber $protected.Number -PartitionNumber $partition.PartitionNumber
    if ($volumePath[0] -notin $recheck.AccessPaths) { throw 'Lab volume association changed' }
    $denied = $false
    try {
        $stream = [IO.File]::Open($marker,[IO.FileMode]::Open,[IO.FileAccess]::Write,[IO.FileShare]::Read)
        try { $stream.WriteByte(0); $stream.Flush($true) }
        finally { $stream.Dispose() }
    } catch [System.UnauthorizedAccessException] { $denied = $true }
      catch [System.IO.IOException] { $denied = $true }
    if (-not $denied) { throw 'Expected write denial after protection' }
    $after = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([IO.File]::ReadAllBytes($marker)))
    if ($after -ne $before) { throw 'Disposable marker changed' }
    if (-not (Assert-XelLabDisk).IsReadOnly) { throw 'Protection no longer present' }
    Write-Output 'PASS Windows post-mount read-only attribute, independent write denial and unchanged generated marker'
    $protected = Assert-XelLabDisk
    python -m deployment.desktop.lab_read $protected.Number $protected.Size
    if ($LASTEXITCODE -ne 0) { throw 'Direct protected-device reader failed' }
    if (-not (Assert-XelLabDisk).IsReadOnly) { throw 'Protection no longer present after direct read' }
    if ([Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([IO.File]::ReadAllBytes($marker))) -ne $before) { throw 'Marker changed during direct read' }
} finally {
    # Release the exact VHD created by this trial. Never make it writable again.
    if (Test-Path -LiteralPath $image) {
        $association = Get-DiskImage -ImagePath $image -ErrorAction SilentlyContinue
        if ($association -and $association.Attached) { Dismount-DiskImage -ImagePath $image -ErrorAction Stop }
    }
}
