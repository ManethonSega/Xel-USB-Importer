# Install a previously verified local development package as the current user.
param([string]$Destination = (Join-Path $env:LOCALAPPDATA 'XelDesktop-dev'),
      [switch]$NoShortcut)
$ErrorActionPreference = 'Stop'
if (-not [IO.Path]::IsPathFullyQualified($Destination)) { throw 'Use an absolute installation folder' }
$source = Join-Path $PSScriptRoot 'XelDesktop'
if (-not (Test-Path -LiteralPath (Join-Path $source 'XelDesktop.exe') -PathType Leaf)) { throw 'Invalid package' }
if (Test-Path -LiteralPath $Destination) { throw 'Existing installation preserved. Choose a new directory.' }
New-Item -ItemType Directory -Path $Destination -ErrorAction Stop | Out-Null
Get-ChildItem -LiteralPath $source -Force | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $Destination -Recurse -ErrorAction Stop
}
$exe = Join-Path $Destination 'XelDesktop.exe'
if (-not $NoShortcut) {
    $menu = [Environment]::GetFolderPath('Programs')
    $link = Join-Path $menu 'Xel USB Importer (development).lnk'
    if (-not (Test-Path -LiteralPath $link)) {
        $shell = New-Object -ComObject WScript.Shell
        $shortcut = $shell.CreateShortcut($link)
        $shortcut.TargetPath = $exe
        $shortcut.WorkingDirectory = $Destination
        $shortcut.Save()
    }
    $startup = Join-Path ([Environment]::GetFolderPath('Startup')) 'Xel Desktop queue coordinator.lnk'
    if (-not (Test-Path -LiteralPath $startup)) {
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut($startup)
        $link.TargetPath = $exe
        $link.Arguments = '--coordinator'
        $link.WorkingDirectory = $Destination
        $link.WindowStyle = 7
        $link.Save()
    }
}
Write-Output "Installed at $exe"
