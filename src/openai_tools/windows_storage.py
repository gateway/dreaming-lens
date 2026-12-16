"""Create private Windows state directories atomically, retaining existing ACLs."""

from __future__ import annotations

from pathlib import Path

from .windows_paths import check_paths, powershell

CREATE_DIRECTORY = r"""$ErrorActionPreference = 'Stop'
try {
    $path = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
    $security = New-Object Security.AccessControl.DirectorySecurity
    $security.SetOwner($sid)
    $security.SetAccessRuleProtection($true, $false)
    $rule = New-Object Security.AccessControl.FileSystemAccessRule(
        $sid, 'FullControl', 'ContainerInherit, ObjectInherit', 'None', 'Allow')
    $security.AddAccessRule($rule)
    [void][IO.Directory]::CreateDirectory($path, $security)
    $acl = Get-Acl -LiteralPath $path
    $trusted = @($sid.Value, 'S-1-5-18', 'S-1-5-32-544')
    $full = [Security.AccessControl.FileSystemRights]::FullControl
    $containers = [Security.AccessControl.InheritanceFlags]::ContainerInherit
    $objects = [Security.AccessControl.InheritanceFlags]::ObjectInherit
    $inheritable = $false
    foreach ($entry in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
        if ($entry.AccessControlType -eq 'Deny' -or
            $trusted -notcontains $entry.IdentityReference.Value) { throw 'unsafe ACL' }
        if ($entry.IdentityReference -eq $sid -and
            ($entry.FileSystemRights -band $full) -eq $full -and
            ($entry.InheritanceFlags -band $containers) -and
            ($entry.InheritanceFlags -band $objects)) {
            $inheritable = $true
        }
    }
    if (-not $inheritable) { throw 'Private state needs inheritable user FullControl.' }
    [Console]::Out.Write('checked')
} catch { exit 1 }
"""


def private_directory(path: Path) -> None:
    path = path.expanduser().absolute()
    check_paths([(path, True)])
    if not path.exists() and not path.parent.exists():
        private_directory(path.parent)
    # The ACL argument applies only on creation, never repairs an existing ACL.
    powershell(CREATE_DIRECTORY, str(path))
