#!/bin/sh
# Sourced by one-shot restore containers. Keep the mounted archives read-only.
set -eu

stop_restore() {
    echo "ERROR: $1" >&2
    exit 1
}

verify_archive() {
    [ -s "$1" ] || stop_restore "Missing or empty backup archive."
    expected=$(awk -v name="backup/$(basename "$1")" '
        {gsub(/\\/, "/", $2); if ($2 == name) print tolower($1)}
    ' /backup/SHA256SUMS.txt)
    actual=$(sha256sum "$1")
    [ "$expected" = "$(printf '%s' "$actual" | cut -d ' ' -f 1)" ] ||
        stop_restore "Backup checksum mismatch or missing entry. Verify SHA256SUMS.txt."
}

lock_volume() {
    root=$1
    pending="$root/.museum-restore-v1"
    ready="$pending/ready"
    mkdir -p "$root"
    exec 9<"$root"
    flock -n 9 || stop_restore "Another restore is running."
}

restore_volume() {
    # Extract only into a private, new directory. Preserve failed attempts for
    # inspection. A validated directory is renamed once on the same filesystem.
    [ ! -L "$pending" ] && [ ! -L "$ready" ] || stop_restore "Unsafe staging path."
    if [ ! -d "$ready" ]; then
        others=$(find "$root" -mindepth 1 -maxdepth 1 ! -name .museum-restore-v1 -print -quit)
        [ -z "$others" ] || stop_restore "Existing data without a completion marker. Preserve it and restore into an empty volume."
        verify_archive "$1"
        mkdir -p "$pending"
        stage=$(mktemp -d "$pending/incomplete.XXXXXXXX")
        tar -xf "$1" --exclude='.content-initialized' --exclude='.museum-restore-v1' -C "$stage"
        validate_contents "$stage"
        mv -T "$stage" "$ready"
    fi

    # A restart can continue a publication interrupted after any top-level
    # rename. Never overwrite files that another process created meanwhile.
    find "$ready" -mindepth 1 -maxdepth 1 -exec mv -n -t "$root" -- {} +
    remaining=$(find "$ready" -mindepth 1 -print -quit)
    [ -z "$remaining" ] || stop_restore "Existing files conflict with the restore. No files were replaced."
    validate_contents "$root"
}
