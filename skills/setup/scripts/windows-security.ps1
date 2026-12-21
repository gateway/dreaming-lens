# Shared by the native bootstrap and the Python installer. No credential access.
param([string]$Directory)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0

function Assert-LocalUserPath([string]$Path) {
    if ($Path -notmatch '^[A-Za-z]:[\\/]' -or $Path -match '(^|[\\/])\.\.?([\\/]|$)' -or
        $Path.Substring(2).Contains(':')) {
        throw 'Setup needs an absolute local user directory without dot components or streams.'
    }
    $full = [IO.Path]::GetFullPath($Path).TrimEnd('\', '/')
    $profile = [IO.Path]::GetFullPath($env:USERPROFILE).TrimEnd('\', '/') + '\'
    if (-not $full.StartsWith($profile, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Setup home must be inside your user profile; no global or admin installation.'
    }
    $component = $full
    while ($component) {
        if (Test-Path -LiteralPath $component) {
            $item = Get-Item -LiteralPath $component -Force
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw 'Setup paths must not contain symlinks, junctions or reparse points.'
            }
        }
        $parent = [IO.Path]::GetDirectoryName($component)
        if ($parent -eq $component) { break }
        $component = $parent
    }
    return $full
}

function Initialize-PrivateDirectory([string]$Path) {
    $full = Assert-LocalUserPath $Path
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
    if (-not (Test-Path -LiteralPath $full)) {
        $parent = [IO.Path]::GetDirectoryName($full)
        if (-not (Test-Path -LiteralPath $parent)) { Initialize-PrivateDirectory $parent }
        $security = New-Object Security.AccessControl.DirectorySecurity
        $security.SetOwner($sid)
        $security.SetAccessRuleProtection($true, $false)
        $rule = New-Object Security.AccessControl.FileSystemAccessRule(
            $sid, 'FullControl', 'ContainerInherit, ObjectInherit', 'None', 'Allow')
        $security.AddAccessRule($rule)
        # Windows PowerShell 5.1 creates the directory with its private ACL atomically.
        [void][IO.Directory]::CreateDirectory($full, $security)
    }
    if (-not [IO.Directory]::Exists($full)) { throw 'Setup path must be a directory.' }
    $acl = Get-Acl -LiteralPath $full
    if ($acl.GetOwner([Security.Principal.SecurityIdentifier]) -ne $sid) {
        throw 'Private Setup directories must be owned by you; existing data retained.'
    }
    $rules = $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])
    $fullControl = $false
    foreach ($entry in $rules) {
        if ($entry.AccessControlType -eq 'Deny' -or $entry.IdentityReference -ne $sid) {
            throw 'Private Setup directory ACL is unsafe; existing data retained.'
        }
        if (($entry.FileSystemRights -band [Security.AccessControl.FileSystemRights]::FullControl) -eq
            [Security.AccessControl.FileSystemRights]::FullControl -and
            ($entry.InheritanceFlags -band [Security.AccessControl.InheritanceFlags]::ContainerInherit) -and
            ($entry.InheritanceFlags -band [Security.AccessControl.InheritanceFlags]::ObjectInherit)) {
            $fullControl = $true
        }
    }
    if (-not $fullControl) { throw 'Private Setup directory needs inheritable user FullControl.' }
}

if ($Directory) { Initialize-PrivateDirectory $Directory }
