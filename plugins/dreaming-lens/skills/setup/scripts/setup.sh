#!/bin/sh
# Explicit Setup only. Official uv release archives and executable SHA-256 pins.
set -eu
umask 077

fail() { printf 'Dreaming Lens Setup: %s\n' "$1" >&2; exit 1; }
# Git Bash/MSYS delegates to native PowerShell before POSIX tools or paths are used.
case "$(uname -s)" in
    MINGW*|MSYS*)
        script_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
        native_script=$(cygpath -w "$script_dir/setup.ps1")
        system_root=${SYSTEMROOT:-${SystemRoot:-}}
        [ -n "$system_root" ] || fail '[powershell-host] Windows system directory unavailable.'
        system_root=$(cygpath -u "$system_root")
        # Sysnative reaches the 64-bit host from a 32-bit MSYS process.
        powershell="$system_root/Sysnative/WindowsPowerShell/v1.0/powershell.exe"
        if [ ! -x "$powershell" ]; then
            powershell="$system_root/System32/WindowsPowerShell/v1.0/powershell.exe"
        fi
        [ -x "$powershell" ] || fail '[powershell-host] Native Windows PowerShell unavailable.'
        native_modules=$(cygpath -w "$system_root/System32/WindowsPowerShell/v1.0/Modules")
        # An intermediate Bash inherits PS7 modules that Windows PowerShell cannot load.
        unset PSModulePath PSMODULEPATH
        if [ "$#" -eq 2 ] && [ "$1" = --home ]; then
            native_home=$(cygpath -aw "$2")
            PSModulePath="$native_modules" MSYS2_ARG_CONV_EXCL='*' exec "$powershell" -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "$native_script" --home "$native_home"
        fi
        PSModulePath="$native_modules" MSYS2_ARG_CONV_EXCL='*' exec "$powershell" -NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "$native_script" "$@"
        ;;
esac

lens_home="${HOME:?HOME must be set}/.local/share/dreaming-lens"
while [ "$#" -gt 0 ]; do
    case "$1" in
        --home) [ "$#" -ge 2 ] || fail '--home needs an absolute directory.'; lens_home=$2; shift 2 ;;
        --help) printf 'Usage: sh setup.sh [--home /absolute/private-directory]\n'; exit 0 ;;
        *) fail 'Unknown argument. Use --help.' ;;
    esac
done
case "$lens_home" in
    /*) ;;
    *) fail 'Setup needs an absolute private home.' ;;
esac
case "$lens_home/" in
    *'/../'*|*'/./'*|*'//'*) fail 'Use an absolute home without dot or empty components.' ;;
esac
script_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
plugin=$(CDPATH='' cd -- "$script_dir/../../.." && pwd -P)
case "$lens_home/" in "$plugin/"*) fail 'Setup home must be outside the plugin/cache.' ;; esac

platform="$(uname -s)-$(uname -m)"
case "$platform" in
    Darwin-arm64)
        target=aarch64-apple-darwin
        archive_hash=9e859ab62a9ad9a37ad8f33bb6982fd1529f1d6cd166355b77eb30fec703a5e5
        binary_hash=e3884223f0cef50c8691167411c9607bc9f4dbf62f936a783abc8a5a250cde80 ;;
    Darwin-x86_64)
        target=x86_64-apple-darwin
        archive_hash=3d03adbdd9f943190a6cc21042396d084f5389a2f2fdeea947616ed8f39d90f5
        binary_hash=36fc64e507ab150f21bc2dc37a3550842bbbe3e6d5ef88d5b30740932faeac99 ;;
    Linux-x86_64)
        target=x86_64-unknown-linux-gnu
        archive_hash=f5721ccf97321af0b405ca7d615a830a332848e3dfb293bcd93e95c829ab37a9
        binary_hash=fda5e412160c585c039bea2c455e43e7d1897f9894a2a76e5f6530fd8be7f313 ;;
    Linux-aarch64|Linux-arm64)
        target=aarch64-unknown-linux-gnu
        archive_hash=0fde2c32458c8679c6abfd391a99a3c313527d777859ac2331aa9882bff0aa9e
        binary_hash=546c03bdf8d2beea9ec9400f004123331670027fc278348983c82b25eafe1ce8 ;;
    *) fail 'Supported platforms are macOS and glibc Linux on Intel/ARM 64-bit.' ;;
esac
for utility in curl tar gzip mkdir stat id mktemp rm rmdir mv chmod env awk; do
    command -v "$utility" >/dev/null 2>&1 || fail "Required operating-system tool unavailable: $utility."
done
if command -v sha256sum >/dev/null 2>&1; then
    hash() { sha256sum "$1" | awk '{print $1}'; }
elif command -v shasum >/dev/null 2>&1; then
    hash() { shasum -a 256 "$1" | awk '{print $1}'; }
else
    fail 'Operating-system SHA-256 utility unavailable.'
fi

safe_directory() {
    component=$1
    while [ "$component" != / ]; do
        [ ! -L "$component" ] || fail 'Setup paths must not contain symlinks.'
        component=${component%/*}
        [ -n "$component" ] || component=/
    done
    mkdir -p -- "$1"
    case "$platform" in
        Darwin-*) permissions=$(stat -f '%u:%Lp' "$1") ;;
        *) permissions=$(stat -c '%u:%a' "$1") ;;
    esac
    [ "$permissions" = "$(id -u):700" ] || fail 'Private Setup directories must be owned by you with mode 700; existing data retained.'
}
safe_directory "$lens_home"
safe_directory "$lens_home/bootstrap"
tools="$lens_home/bootstrap"
lock="$tools/.setup-lock"
mkdir -- "$lock" 2>/dev/null || fail 'Another Setup may be running, or a previous lock remains. Existing data retained.'
download=
cleanup() {
    if [ -n "$download" ]; then rm -rf -- "$download"; fi
    rmdir -- "$lock"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
cache="$tools/uv-0.13.13-$target"
uv="$cache/uv"
if [ -e "$cache" ] || [ -L "$cache" ]; then
    safe_directory "$cache"
    [ ! -L "$uv" ] && [ -f "$uv" ] && [ -x "$uv" ] || fail 'Incomplete or unsafe private uv cache retained.'
    [ "$(hash "$uv")" = "$binary_hash" ] || fail 'Private uv checksum mismatch; modified cache retained.'
else
    download=$(mktemp -d "$tools/.download.XXXXXXXX")
    printf 'Preparing private Dreaming Lens tools (first use needs internet)…\n' >&2
    env -i HOME="$HOME" PATH="$PATH" curl -q --proto '=https' --tlsv1.2 \
        --fail --silent --show-error --location --connect-timeout 15 --max-time 120 \
        --max-filesize 60000000 \
        "https://github.com/astral-sh/uv/releases/download/0.13.13/uv-$target.tar.gz" \
        --output "$download/archive" || fail 'Official tools download failed. Check your connection and retry Setup.'
    [ "$(hash "$download/archive")" = "$archive_hash" ] || fail 'Official tools archive checksum mismatch.'
    # Never extract archive paths onto disk. Only the named binary goes to a new file.
    tar -tzf "$download/archive" > "$download/members" || fail 'Invalid official tools archive.'
    while IFS= read -r member; do
        case "$member" in
            "uv-$target/"|"uv-$target/uv"|"uv-$target/uvx") ;;
            *) fail 'Unsafe official tools archive member.' ;;
        esac
    done < "$download/members"
    mkdir "$download/ready"
    tar -xOf "$download/archive" "uv-$target/uv" > "$download/ready/uv" || fail 'Cannot read official uv executable.'
    [ "$(hash "$download/ready/uv")" = "$binary_hash" ] || fail 'Official uv executable checksum mismatch.'
    chmod 700 "$download/ready/uv"
    mv -- "$download/ready" "$cache"
fi
# A clean environment keeps API keys, user indexes/config and Python overrides out
# of dependency setup. Managed Python/cache stay private; no shell profile changes.
safe_directory "$tools/cache"
safe_directory "$tools/python"
env -i HOME="$HOME" PATH="$PATH" LANG="${LANG:-C}" \
    UV_CACHE_DIR="$tools/cache" UV_PYTHON_INSTALL_DIR="$tools/python" \
    "$uv" run --no-project --no-config --no-env-file --managed-python --python 3.11 \
    python -I "$script_dir/setup.py" --home "$lens_home" --uv "$uv"
