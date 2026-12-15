#!/usr/bin/env bash
# Standalone installer for the Frame Forge Linux desktop application.
set -euo pipefail

repo=SirNoName2705/frame-forge
share=${XDG_DATA_HOME:-$HOME/.local/share}
base=$share/frame-forge
config=${XDG_CONFIG_HOME:-$HOME/.config}/frame-forge/installer
export PATH="$HOME/.local/bin:/usr/sbin:/sbin:$PATH"
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
as_root() { if ((EUID == 0)); then "$@"; else sudo "$@"; fi; }
ask() { printf '%s ' "$1" >&2; IFS= read -r answer || die "Input ended."; }
yesno() { ask "$1 [y/N]"; [[ ${answer,,} == y || ${answer,,} == yes ]]; }

choose_dir() {
    printf '%s\nDefault: %s\n' "$1" "$2" >&2
    ask "Press Enter to use the default, or type a path (spaces are allowed):"
    local path=${answer:-$2}
    case "$path" in '~') path=$HOME ;; '~/'*) path="$HOME/${path:2}" ;; esac
    selected=$(realpath -ms -- "$path")
    if [[ ! -d $selected ]]; then
        ask "Create directory \"$selected\"? [Y/n]"
        case ${answer,,} in
            ''|y|yes) ;;
            *) die "Directory creation declined." ;;
        esac
        mkdir -p -- "$selected"
    fi
    [[ -w $selected ]] || die "Directory is not writable: $selected"
}

# The loopback driver exposes format and max_openers in its virtual sysfs devices.
find_camera() {
    local sys candidate
    local -a cameras=()
    for sys in /sys/devices/virtual/video4linux/video*; do
        [[ -e $sys/format && -e $sys/max_openers && -c /dev/${sys##*/} ]] || continue
        candidate=/dev/${sys##*/}
        if [[ -n $requested_camera ]]; then
            if [[ $candidate == "$requested_camera" ]]; then camera=$candidate; return; fi
            continue
        fi
        cameras+=("$candidate")
        if [[ $candidate == "${FRAME_FORGE_VCAM_DEVICE:-}" ]]; then camera=$candidate; return; fi
        if [[ $(<"$sys/name") == "Frame Forge Camera" ]]; then camera=$candidate; fi
    done
    if [[ -z $camera && ${#cameras[@]} == 1 ]]; then camera=${cameras[0]}; fi
    if [[ -z $camera && ${#cameras[@]} -gt 1 ]]; then
        printf 'Available loopback cameras: %s\n' "${cameras[*]}"
        ask "Which device should Frame Forge write to?"
        for candidate in "${cameras[@]}"; do
            if [[ $candidate == "$answer" ]]; then camera=$candidate; return; fi
        done
        die "Choose one of the listed loopback devices."
    fi
}

setup_camera() {
    local requested_camera=${1:-}
    [[ -z $requested_camera || $requested_camera =~ ^/dev/video(0|[1-9][0-9]{0,2})$ ]] ||
        die "Specify a virtual camera such as /dev/video10."
    camera=
    find_camera
    if [[ -z $camera && -n $requested_camera && ( -e $requested_camera || -L $requested_camera ) ]]; then
        die "$requested_camera is already in use by a different device."
    fi
    if [[ -z $camera && ! -d /sys/module/v4l2loopback ]] && ! modinfo v4l2loopback >/dev/null 2>&1; then
        command -v apt-get >/dev/null || die "Install v4l2loopback for $(uname -r) and rerun setup."
        yesno "The kernel module is missing. Install v4l2loopback-dkms and kernel headers using sudo apt?" || die "Camera setup cancelled."
        as_root apt-get update
        as_root apt-get install -y v4l2loopback-dkms "linux-headers-$(uname -r)"
        udevadm settle
        find_camera
    fi
    if [[ -z $camera ]]; then
        local nr=${requested_camera#/dev/video}
        if [[ -z $nr ]]; then
            nr=${FRAME_FORGE_VIDEO_NR:-10}
            [[ $nr =~ ^(0|[1-9][0-9]{0,2})$ ]] || die "Invalid virtual camera number."
            while [[ -e /dev/video$nr ]]; do ((nr+=1)); done
        fi
        local label=${FRAME_FORGE_CARD_LABEL:-Frame Forge Camera}
        [[ $label =~ ^[[:alnum:]_.\ -]+$ ]] || die "Invalid virtual camera label."
        if [[ -d /sys/module/v4l2loopback ]]; then
            if ! command -v v4l2loopback-ctl >/dev/null; then
                command -v apt-get >/dev/null || die "Install v4l2loopback-ctl and rerun setup."
                yesno "Install the missing v4l2loopback-utils package using sudo apt?" || die "Camera setup cancelled."
                as_root apt-get update
                as_root apt-get install -y v4l2loopback-utils
            fi
            yesno "Add /dev/video$nr to the running v4l2loopback module for this boot using sudo?" || die "Camera setup cancelled."
            as_root v4l2loopback-ctl add -n "$label" -x 1 "/dev/video$nr"
        else
            yesno "Load v4l2loopback and configure /dev/video$nr at boot using sudo?" || die "Camera setup cancelled."
            as_root modprobe v4l2loopback devices=1 video_nr="$nr" "card_label=$label" exclusive_caps=1
            printf '%s\n' v4l2loopback | as_root tee /etc/modules-load.d/frame-forge-v4l2loopback.conf >/dev/null
            printf 'options v4l2loopback devices=1 video_nr=%s card_label="%s" exclusive_caps=1\n' "$nr" "$label" |
                as_root tee /etc/modprobe.d/frame-forge-v4l2loopback.conf >/dev/null
        fi
        udevadm settle
        find_camera
    fi
    [[ -n $camera ]] || die "The kernel did not create a loopback camera."
    if [[ ! -w $camera || ! -r $camera ]]; then
        yesno "Grant the active desktop user access to $camera using a sudo udev rule?" || die "Camera access required."
        printf 'SUBSYSTEM=="video4linux", KERNEL=="%s", TAG+="uaccess"\n' "${camera##*/}" |
            as_root tee /etc/udev/rules.d/70-frame-forge-v4l2loopback.rules >/dev/null
        as_root udevadm control --reload-rules
        as_root udevadm trigger --subsystem-match=video4linux --sysname-match="${camera##*/}"
        udevadm settle
    fi
    [[ -r $camera && -w $camera ]] || die "Your user cannot access $camera. Rerun from the active desktop session."
    printf 'Virtual camera: %s\n' "$camera"
}

release_tag() {
    tag=${FRAME_FORGE_VERSION:-}
    if [[ -z $tag ]]; then
        tag=$(curl -fsSL "https://api.github.com/repos/$repo/tags?per_page=100" |
            sed -nE 's/^[[:space:]]*"name": "(v[0-9]+\.[0-9]+\.[0-9]+)",?$/\1/p' | sort -Vr | head -n1)
    fi
    [[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "Could not resolve a stable version. Set FRAME_FORGE_VERSION to a release tag."
}

prepare_data() {
    local suggested=$base/local dir old
    if [[ -s $config/data-dir ]]; then IFS= read -r suggested < "$config/data-dir"
    elif [[ -d $PWD/local/presets && -f $PWD/pyproject.toml ]]; then suggested=$PWD/local
    elif [[ -d $base/models && ! -d $suggested ]]; then suggested=$base
    fi
    choose_dir "Folder for models, presets and recordings:" "${FRAME_FORGE_LOCAL_DIR:-$suggested}"
    data=$selected
    for dir in models nvidia presets samples config logs; do
        old=$data/container-state/$dir
        case $dir in
            logs) [[ ! -d $data/container-logs ]] || old=$data/container-logs ;;
            presets) [[ ! -d ${XDG_CONFIG_HOME:-$HOME/.config}/frame-forge/presets ]] ||
                old=${XDG_CONFIG_HOME:-$HOME/.config}/frame-forge/presets ;;
        esac
        if [[ ! -e $data/$dir && -d $old && -w $old ]]; then ln -s -- "$old" "$data/$dir"; fi
        mkdir -p -- "$data/$dir"
        [[ -w $data/$dir ]] || die "Data directory is not writable: $data/$dir"
    done
}

write_launcher() {
    local starter=$config/start-$mode entry=$share/applications/frame-forge.desktop escaped
    mkdir -p "$config" "$share/applications"
    local tmp
    tmp=$(mktemp "$config/.start.XXXXXX")
    { echo '#!/usr/bin/env bash'; printf 'exec '; printf '%q ' "${launch[@]}"; printf '"$@"\n'; } > "$tmp"
    chmod 755 "$tmp"
    mv -fT -- "$tmp" "$starter"
    # Desktop Entry Exec has its own quoting, followed by desktop string unescaping.
    escaped=${starter//\\/\\\\}; escaped=${escaped//\"/\\\"}
    escaped=${escaped//\$/\\\$}; escaped=${escaped//\`/\\\`}; escaped=${escaped//%/%%}
    escaped=${escaped//\\/\\\\}
    local icon=camera-web icon_dir=$share/icons/hicolor/256x256/apps
    mkdir -p "$icon_dir"
    if [[ -s $icon_dir/frame-forge.png ]]; then icon=frame-forge
    elif curl -fsSL "https://raw.githubusercontent.com/$repo/$tag/data/frame-forge.png" -o "$scratch/icon.png"; then
        install -m 644 "$scratch/icon.png" "$icon_dir/frame-forge.png"
        icon=frame-forge
    fi
    tmp=$(mktemp "$share/applications/.frame-forge.XXXXXX")
    printf '[Desktop Entry]\nType=Application\nName=Frame Forge\nExec="%s"\nIcon=%s\nTerminal=false\nCategories=AudioVideo;Video;\n' "$escaped" "$icon" > "$tmp"
    chmod 644 "$tmp"
    mv -fT -- "$tmp" "$entry"
    printf '%s\n' "$data" > "$config/data-dir"
}

show_first_start() {
    printf 'Open Frame Forge from your application menu, or run:\n  %q\n' "$config/start-$mode"
    echo "Select Live Camera and choose your physical camera under Camera (V4L2) to see its preview."
    echo "Select Activate when you want to send Frame Forge video to the virtual camera."
}

native_libraries() {
    local env_dir=$1 plugin missing
    local plugins=("$env_dir"/lib/python*/site-packages/PySide6/Qt/plugins/platforms/libqxcb.so
                   "$env_dir"/lib/python*/site-packages/PySide6/Qt/plugins/platforms/libqwayland*.so)
    missing=$(for plugin in "${plugins[@]}"; do
        [[ ! -f $plugin ]] || ldd "$plugin"
    done | awk '/not found/ {print $1}' | sort -u)
    [[ -n $missing ]] || return 0
    printf 'Missing Qt desktop libraries:\n%s\n' "$missing"
    command -v apt-get >/dev/null && yesno "Install the Qt display dependencies with sudo apt?" ||
        die "Install the listed libraries and rerun setup."
    sudo apt-get update
    sudo apt-get install -y --no-install-recommends libdbus-1-3 libegl1 libfontconfig1 libgl1 \
        libxkbcommon-x11-0 libwayland-client0 libwayland-cursor0 libwayland-egl1 \
        libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
        libxcb-render-util0 libxcb-shape0 libxcb-shm0 libxcb-sync1 libxcb-xfixes0 \
        libxcb-xinerama0 libxcb-xkb1
}

native_install() {
    local suggested=$base
    [[ ! -s $config/install-dir ]] || IFS= read -r suggested < "$config/install-dir"
    choose_dir "Desktop installation folder:" "$suggested"
    local target=$selected
    prepare_data
    command -v uv >/dev/null || (
        curl -fsSL https://astral.sh/uv/install.sh -o "$scratch/install-uv.sh"
        UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh "$scratch/install-uv.sh"
    )
    local project=$target/releases/$tag
    if [[ ! -e $project ]]; then
        mkdir -p -- "$target/releases"
        local stage
        stage=$(mktemp -d "$target/releases/.staging.XXXXXXXX")
        staged_release=$stage
        curl -fsSL "https://codeload.github.com/$repo/tar.gz/refs/tags/$tag" -o "$scratch/source.tar.gz"
        tar -xzf "$scratch/source.tar.gz" --strip-components=1 -C "$stage"
        mv -T -- "$stage" "$project"
        staged_release=
    fi
    [[ -f $project/uv.lock ]] || die "Missing release files at $project"
    uv sync --project "$project" --locked --no-dev --inexact
    native_libraries "$project/.venv"
    local app=$project/.venv/bin/frame-forge
    [[ -x $app ]] || die "Missing application launcher at $app"
    launch=(env "PATH=$project/.venv/bin:$PATH" "FRAME_FORGE_LOCAL_DIR=$data" "FRAME_FORGE_LOGS_DIR=$data/logs"
        "FRAME_FORGE_VCAM_DEVICE=$camera" "$app")
    write_launcher
    printf '%s\n' "$target" > "$config/install-dir"
    # Ask the app itself so the reported CUDA ordinal and supported profiles match Models & Setup.
    local gpu
    gpu=$("$project/.venv/bin/python" -c 'from frame_forge.ui.models_setup import cuda_device, _STUDIO_PROFILES
import os
name, cap = cuda_device(int(os.getenv("FRAME_FORGE_GPU_ID", "0")))
if cap in _STUDIO_PROFILES: print(name)')
    if [[ -n $gpu ]]; then
        if ! FRAME_FORGE_LOCAL_DIR="$data" "$project/scripts/setup_nvidia_local.sh" --verify >/dev/null 2>&1; then
            printf '%s\n' "NVIDIA ${gpu#NVIDIA } detected — optional Studio pack:" \
                "  • Effects:  Eye Contact, GPU Background, AI Relighting" \
                "  • Requires: gcc and a free NGC key. You can also add models later in Settings / Models & Setup."
            if yesno "Download NVIDIA Studio pack now?" && ! install_native_models "$project"; then
                echo "Desktop base setup completed. NVIDIA Studio setup did not finish." >&2
                echo "Troubleshoot the error above, then rerun the installer to retry NVIDIA Studio setup."
                show_first_start
                return 1
            fi
        fi
    fi
    echo "Manage optional models in Models & Setup."
    echo "Frame Forge desktop setup is complete."
    show_first_start
}

install_native_models() {
    local project=$1 key
    if [[ $accept_nvidia_eula != yes ]] && ! confirm_nvidia_terms "$project"; then
        echo "NVIDIA Studio download skipped."
        return 0
    fi
    printf 'NGC Catalog key (hidden, press Enter to skip): ' >&2
    IFS= read -rs key || die "Input ended."
    printf '\n'
    if [[ -z $key ]]; then
        echo "NVIDIA Studio download skipped."
        return 0
    fi
    local -a options=(--cores vfx,ar)
    # Older pinned releases predate the flag. Consent was already obtained above.
    if "$project/scripts/setup_nvidia_local.sh" --help | grep -q -- '--accept-nvidia-eula'; then
        options+=(--accept-nvidia-eula)
    fi
    if ! command -v ngc >/dev/null && [[ ! -x $HOME/.local/bin/ngc ]]; then
        if ! yesno "Install official NVIDIA NGC CLI to ~/.local/bin/ngc?"; then
            echo "NVIDIA Studio download skipped."
            return 0
        fi
        options+=(--install-ngc-cli)
    fi
    ask "[1] Recommended Video Effects + Eye Contact (default)  [2] Video Effects only  [3] All VFX + AR packages supported by Frame Forge  [4] SDK cores only"
    case $answer in
        ""|1) ;;
        2) options+=(--ar-features none) ;;
        3) options+=(--vfx-features all --ar-features all) ;;
        4) options+=(--vfx-features none --ar-features none) ;;
        *) echo "Invalid feature selection." >&2; return 1 ;;
    esac
    if ! command -v gcc >/dev/null; then
        if ! command -v apt-get >/dev/null || ! yesno "Install the compiler for Studio effects using sudo apt?"; then
            echo "Install gcc and libc headers before retrying Studio setup." >&2
            return 1
        fi
        sudo apt-get install -y build-essential || return 1
    fi
    echo "Installing the NVIDIA runtime, then downloading and verifying Studio files. Downloads and the local model build can take several minutes."
    uv sync --project "$project" --locked --no-dev --extra rtx || return 1
    FRAME_FORGE_LOCAL_DIR="$data" NGC_CLI_API_KEY="$key" NGC_API_KEY="$key" "$project/scripts/setup_nvidia_local.sh" "${options[@]}" || return 1
    echo "NVIDIA Studio files verified. Open Frame Forge to load them. If it is already open, close it and start it again."
}

confirm_nvidia_terms() {
    local project=$1 license_url=https://www.nvidia.com/en-us/agreements/enterprise-software
    printf '%s\n' \
        "Review the NVIDIA terms before downloading Maxine SDKs, models or the NGC CLI." \
        "Software License Agreement: $license_url/nvidia-software-license-agreement/" \
        "AI Product Terms: $license_url/product-specific-terms-for-ai-products/" \
        "Open Model License (VFX): $license_url/nvidia-open-model-license/" \
        "Community Model License (AR): https://www.nvidia.com/content/dam/en-zz/Solutions/license-agreements/enterprise-software/NVIDIA-Models-Community-License-2025-04-15-FINAL.pdf" \
        "NGC Terms of Use: https://ngc.nvidia.com/legal/terms" \
        "See $project/THIRD_PARTY_NOTICES.md and the license PDFs included in the SDKs and model packages." >&2
    if [[ ! -t 0 ]]; then
        echo "Review the NVIDIA terms and pass --accept-nvidia-eula to authorize downloads." >&2
        return 1
    fi
    printf '%s ' "Do you accept the NVIDIA Maxine SDK, Model License and NGC terms? [y/N]" >&2
    IFS= read -r answer && [[ ${answer,,} == y || ${answer,,} == yes ]]
}

# [DOCKER-ARCHIVED: BL-0084 — re-enable in BL-0089]
# The previous Docker installer and socket helper are preserved in Git history.
main() {
    local usage="Usage: bash install.sh [--accept-nvidia-eula] | --camera-only [/dev/videoN]"
    if [[ ${1:-} == --help ]]; then
        printf '%s\n' "$usage"
        return
    fi
    if [[ ${1:-} == --camera-only ]]; then
        [[ $# -le 2 ]] || die "$usage"
        setup_camera "${2:-}"
        return
    fi
    local accept_nvidia_eula=no
    if [[ ${1:-} == --accept-nvidia-eula ]]; then
        accept_nvidia_eula=yes
        shift
    fi
    [[ $EUID -ne 0 ]] || die "Run as your desktop user. The camera step requests sudo if needed."
    [[ $# == 0 ]] || die "$usage"
    mode=desktop
    echo "The native Desktop application includes camera preview, Image Tune and fault simulation without AI downloads."
    echo "Background Blur and Studio Dim can run on CPU with the optional Portable ONNX background model in Models & Setup. That download needs no NVIDIA GPU or key."
    mkdir -p -- "$config"
    exec {lock_fd}>"$config/install.lock"
    flock "$lock_fd"
    setup_camera
    release_tag
    scratch=$(mktemp -d)
    trap 'rm -rf -- "$scratch"; if [[ -n ${staged_release:-} ]]; then rm -rf -- "$staged_release"; fi' EXIT
    native_install
}

# At top level BASH_SOURCE is empty for a script streamed to Bash.
# Keep stdin available for scripted answers when running a saved install.sh.
if [[ -z ${BASH_SOURCE[0]:-} && ! -t 0 ]]; then
    { exec {tty_fd}<>/dev/tty; } 2>/dev/null || die "Run this command from a terminal on the Linux host."
    main "$@" <&"$tty_fd"
else
    main "$@"
fi
