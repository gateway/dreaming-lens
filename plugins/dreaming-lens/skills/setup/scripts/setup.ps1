# Explicit Setup only: Windows 11 x64, Windows PowerShell 5.1, no admin or globals.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0
$stage = 'arguments'

try {
    $installHome = Join-Path $env:LOCALAPPDATA 'DreamingComputers\DreamingLens'
    for ($index = 0; $index -lt $args.Count; $index++) {
        switch ($args[$index]) {
            '--help' { Write-Output 'Usage: powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File setup.ps1 [--home absolute-user-directory]'; exit 0 }
            '--home' {
                $index++
                if ($index -ge $args.Count) { throw '--home needs an absolute user directory.' }
                $installHome = $args[$index]
            }
            default { throw 'Unknown argument. Use --help.' }
        }
    }
    $stage = 'platform'
    if ($PSVersionTable.PSEdition -ne 'Desktop' -or
        $PSVersionTable.PSVersion.Major -ne 5 -or
        $PSVersionTable.PSVersion.Minor -ne 1 -or
        [Environment]::OSVersion.Platform -ne 'Win32NT' -or
        [Environment]::OSVersion.Version.Build -lt 22000 -or
        -not [Environment]::Is64BitProcess -or
        [Runtime.InteropServices.RuntimeInformation, mscorlib]::OSArchitecture -ne 'X64') {
        throw 'Native Setup requires Windows 11 x64 and 64-bit Windows PowerShell 5.1.'
    }
    $stage = 'home-path'
    . (Join-Path $PSScriptRoot 'windows-security.ps1')
    $installHome = Assert-LocalUserPath $installHome
    $plugin = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../..')).TrimEnd('\') + '\'
    if (($installHome + '\').StartsWith($plugin, [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Setup home must be outside the plugin/cache.'
    }
    $stage = 'home-acl'
    Initialize-PrivateDirectory $installHome
    $tools = Join-Path $installHome 'bootstrap'
    $stage = 'bootstrap-acl'
    Initialize-PrivateDirectory $tools
    $lockPath = Join-Path $tools '.setup-lock'
    [void](Assert-LocalUserPath $lockPath)
    # Exclusive OS handle is released on process termination; never remove another lock.
    $stage = 'bootstrap-lock'
    try {
        $lock = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
    } catch { throw 'Another Setup may be running, or lock is unsafe; existing data retained.' }
    try {
        $target = 'x86_64-pc-windows-msvc'
        $archiveHash = 'b656d0fee47bfac6d2656743c74131b248aaadcfa7359fa0b0c05b07d8ed576a'
        $binaryHash = '4a12fcdd93f9502ee58f5919c4492c70ceeff9380990f5a8eb296837afa2defd'
        $cache = Join-Path $tools "uv-0.13.13-$target"
        $uv = Join-Path $cache 'uv.exe'
        $stage = 'uv-cache'
        if (Test-Path -LiteralPath $cache) {
            Initialize-PrivateDirectory $cache
            [void](Assert-LocalUserPath $uv)
            if (-not [IO.File]::Exists($uv) -or
                (Get-FileHash -LiteralPath $uv -Algorithm SHA256).Hash -ne $binaryHash) {
                throw 'Incomplete, modified or unsafe private uv cache retained.'
            }
        } else {
            $stage = 'download-acl'
            $download = Join-Path $tools ('.download-' + [Guid]::NewGuid().ToString('N'))
            Initialize-PrivateDirectory $download
            try {
                Write-Host 'Preparing private Dreaming Lens tools (first use needs internet)...'
                $stage = 'uv-download'
                $archive = Join-Path $download 'archive.zip'
                [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
                $url = [Uri]"https://github.com/astral-sh/uv/releases/download/0.13.13/uv-$target.zip"
                for ($redirect = 0; $redirect -lt 6; $redirect++) {
                    if ($url.Scheme -ne 'https') { throw 'Official tools redirect must use HTTPS.' }
                    $request = [Net.WebRequest]::Create($url)
                    $request.AllowAutoRedirect = $false
                    $request.Timeout = 120000
                    $request.ReadWriteTimeout = 120000
                    $response = $request.GetResponse()
                    if ([int]$response.StatusCode -lt 300 -or [int]$response.StatusCode -ge 400) { break }
                    try { $url = New-Object Uri($url, $response.Headers['Location']) }
                    finally { $response.Dispose() }
                }
                if ($redirect -eq 6) { throw 'Official tools download exceeded redirect limit.' }
                try {
                    if ($response.ResponseUri.Scheme -ne 'https' -or $response.ContentLength -gt 60000000) {
                        throw 'Unsafe official tools download response.'
                    }
                    $inputStream = $response.GetResponseStream()
                    $outputStream = [IO.File]::Create($archive)
                    try {
                        $buffer = New-Object byte[] 65536
                        $total = 0
                        $deadline = [DateTime]::UtcNow.AddSeconds(120)
                        while (($count = $inputStream.Read($buffer, 0, $buffer.Length)) -gt 0) {
                            $total += $count
                            if ($total -gt 60000000 -or [DateTime]::UtcNow -gt $deadline) {
                                throw 'Official tools download exceeded size or time limit.'
                            }
                            $outputStream.Write($buffer, 0, $count)
                        }
                    } finally { $outputStream.Dispose(); $inputStream.Dispose() }
                } finally { $response.Dispose() }
                $stage = 'uv-archive-checksum'
                if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $archiveHash) {
                    throw 'Official tools archive checksum mismatch.'
                }
                $stage = 'uv-extraction'
                Add-Type -AssemblyName System.IO.Compression.FileSystem
                $zip = [IO.Compression.ZipFile]::OpenRead($archive)
                try {
                    $names = @($zip.Entries | ForEach-Object { $_.FullName })
                    if ($names.Count -ne 3 -or @($names | Sort-Object -Unique).Count -ne 3 -or
                        @($names | Where-Object { $_ -notin @('uv.exe', 'uvw.exe', 'uvx.exe') }).Count) {
                        throw 'Unsafe official tools archive inventory.'
                    }
                    $ready = Join-Path $download 'ready'
                    Initialize-PrivateDirectory $ready
                    [IO.Compression.ZipFileExtensions]::ExtractToFile($zip.GetEntry('uv.exe'), (Join-Path $ready 'uv.exe'))
                } finally { $zip.Dispose() }
                $stage = 'uv-binary-checksum'
                if ((Get-FileHash -LiteralPath (Join-Path $ready 'uv.exe') -Algorithm SHA256).Hash -ne $binaryHash) {
                    throw 'Official uv executable checksum mismatch.'
                }
                $stage = 'uv-cache-publish'
                [IO.Directory]::Move($ready, $cache)
            } finally { Remove-Item -LiteralPath $download -Recurse -Force }
        }
        $stage = 'python-acl'
        foreach ($name in @('cache', 'python')) { Initialize-PrivateDirectory (Join-Path $tools $name) }
        # Whitelist a fresh environment: no API keys, user indexes or Python/uv overrides.
        $start = New-Object Diagnostics.ProcessStartInfo
        $start.FileName = $uv
        $start.UseShellExecute = $false
        $start.EnvironmentVariables.Clear()
        foreach ($name in @('SystemRoot', 'WINDIR', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'PROGRAMFILES', 'PROGRAMDATA', 'TEMP', 'TMP')) {
            $value = [Environment]::GetEnvironmentVariable($name)
            if ($value) { $start.EnvironmentVariables[$name] = $value }
        }
        $start.EnvironmentVariables['PSModulePath'] = Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/Modules'
        $start.EnvironmentVariables['UV_CACHE_DIR'] = Join-Path $tools 'cache'
        $start.EnvironmentVariables['UV_PYTHON_INSTALL_DIR'] = Join-Path $tools 'python'
        $start.EnvironmentVariables['UV_PYTHON_INSTALL_BIN'] = 'false'
        $start.EnvironmentVariables['UV_PYTHON_INSTALL_REGISTRY'] = '0'
        $start.Arguments = 'run --no-project --no-config --no-env-file --managed-python --python 3.11 python -I "' +
            (Join-Path $PSScriptRoot 'setup.py') + '" --home "' + $installHome + '" --uv "' + $uv + '"'
        $stage = 'runtime-bootstrap'
        $process = [Diagnostics.Process]::Start($start)
        try {
            $process.WaitForExit()
            if ($process.ExitCode -ne 0) { throw 'Private runtime setup failed; existing data retained.' }
        } finally { $process.Dispose() }
    } finally { $lock.Dispose() }
    exit 0
} catch {
    # OS/download exceptions can contain private paths or proxy details; never print them.
    [Console]::Error.WriteLine("Dreaming Lens Setup failed [$stage]. Check Windows 11 x64, private directory ACLs, lock, bundle, official download/checksums and network. Existing installations and data retained.")
    exit 1
}
