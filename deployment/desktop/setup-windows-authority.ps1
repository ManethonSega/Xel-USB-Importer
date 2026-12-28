# Explicit administrator-only development setup. Do not select original media.
param([ValidateSet('Install','Enable','Disable','Receipt')] [string]$Action,
      [string]$Approvals)
$ErrorActionPreference='Stop'
$principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Run this setup in an administrator shell after verifying the package.' }
$target=Join-Path $env:ProgramFiles 'XelDeviceAuthority'
$exe=Join-Path $target 'XelDeviceAuthority.exe'
$policy=Join-Path $target 'authority.json'
$task='XelDeviceAuthority-Development'
switch($Action){
 'Install' {
  if(-not $Approvals){throw 'Specify reviewed approvals JSON'}
  if((Test-Path -LiteralPath $target) -or (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue)){throw 'Existing installation preserved; review it before upgrading.'}
  New-Item -ItemType Directory -Path $target | Out-Null
  # Explicitly grant SYSTEM and Builtin Administrators only, by invariant SID.
  & icacls.exe $target /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
  if($LASTEXITCODE -ne 0){throw 'Could not establish authority directory ACL'}
  & icacls.exe $target /setowner '*S-1-5-32-544' | Out-Null
  if($LASTEXITCODE -ne 0){throw 'Could not establish authority directory owner'}
  Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'XelDeviceAuthority') -Force | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $target -Recurse }
  $json= & $exe --new-policy $Approvals
  if($LASTEXITCODE -ne 0){throw 'Invalid approvals'}
  [IO.File]::WriteAllText($policy,($json -join "`n"),[Text.UTF8Encoding]::new($false))
  & icacls.exe $policy /setowner '*S-1-5-32-544' | Out-Null
  if($LASTEXITCODE -ne 0){throw 'Could not establish authority policy owner'}
  $taskAction=New-ScheduledTaskAction -Execute $exe -Argument ('--policy "'+$policy+'"') -WorkingDirectory $target
  $trigger=New-ScheduledTaskTrigger -AtStartup
  $settings=New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval ([TimeSpan]::FromMinutes(1)) -MultipleInstances IgnoreNew
  $definition=New-ScheduledTask -Action $taskAction -Trigger $trigger -Settings $settings -Principal (New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest)
  $definition.Settings.Enabled=$false
  Register-ScheduledTask -TaskName $task -InputObject $definition | Out-Null
  Write-Output 'Installed disabled. Enable explicitly using this same setup.'
 }
 'Enable' { Enable-ScheduledTask -TaskName $task | Out-Null; Start-ScheduledTask -TaskName $task }
 'Disable' { Disable-ScheduledTask -TaskName $task | Out-Null; Stop-ScheduledTask -TaskName $task }
 'Receipt' { & $exe --policy $policy --receipt; if($LASTEXITCODE -ne 0){throw 'Authority receipt unavailable'} }
}
