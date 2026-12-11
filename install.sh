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

check_docker() {
    local detail
    if ! command -v docker >/dev/null; then
        printf '%s\n' "Docker is missing. Install Docker Engine: https://docs.docker.com/engine/install/" >&2
        return 1
    fi
    if detail=$(LC_ALL=C docker info --format '{{.ServerVersion}}' 2>&1); then return 0; fi
    printf 'Docker reported:\n%s\n' "$detail" >&2
    case ${detail,,} in
        *'permission denied'*|*'access denied'*|*'operation not permitted'*|*'unauthorized'*)
            printf '%s\n' \
                "This session cannot access Docker. Review https://docs.docker.com/engine/install/linux-postinstall/ or ask your administrator." \
                "After a change to your Docker access, sign out and back in. In a new terminal, run 'docker info' as your desktop user. Rerun setup once it shows a Server section." >&2 ;;
        *)
            printf '%s\n' \
                "Cannot reach the Docker Engine. Start Docker, check 'docker context show' (and DOCKER_HOST if set), then run 'docker info' as your desktop user before retrying." >&2 ;;
    esac
    return 1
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
    image=ghcr.io/sirnoname2705/frame-forge:$tag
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
    if [[ $mode == docker ]]; then
        printf 'Docker command:\n  '
        printf '%q ' "${launch[@]}"; printf '\n'
    fi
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
    printf 'NGC Catalog key (hidden, press Enter to skip): ' >&2
    IFS= read -rs key || die "Input ended."
    printf '\n'
    if [[ -z $key ]]; then
        echo "NVIDIA Studio download skipped."
        return 0
    fi
    local -a options=(--cores vfx,ar)
    if ! command -v ngc >/dev/null && [[ ! -x $HOME/.local/bin/ngc ]]; then
        if ! yesno "Install official NVIDIA NGC CLI to ~/.local/bin/ngc?"; then
            echo "NVIDIA Studio download skipped."
            return 0
        fi
        options+=(--install-ngc-cli)
    fi
    ask "[1] Recommended Video Effects + Eye Contact (default)  [2] Video Effects only  [3] All VFX + AR features  [4] SDK cores only"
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

# Both output formats consume these same typed lists. Environment entries contain
# KEY=value, mounts use the Docker source:destination[:ro] form.
add_mount() {
    [[ $1 != *:* && $2 != *:* ]] || die "Docker bind paths containing a colon are unsupported: $1"
    mounts+=("$1:$2${3:+:$3}")
}

# The GUI can request this one fixed download operation. Only the short-lived
# helper gets the host Docker socket. No commands or paths come from the client.
setup_gpu_helper() {
    local endpoint socket unit_dir script temp
    endpoint=${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}')}
    [[ $endpoint == unix://* && -S ${endpoint#unix://} ]] || die "Studio setup needs a local Docker Engine."
    socket=${endpoint#unix://}
    unit_dir=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
    local helper=(docker run --rm -i --gpus "device=$gpu_uuid" --user "$user" --group-add "$(stat -c %g "$socket")"
        -e HOME=/tmp -e UV_CACHE_DIR=/tmp/uv-cache -e FRAME_FORGE_LOCAL_DIR=/data
        -e FRAME_FORGE_GPU_ID=0 -e "FRAME_FORGE_HOST_NVIDIA_DIR=$(realpath "$data/nvidia")"
        -v "$(realpath "$data/nvidia"):/data/nvidia" -v "$socket:/var/run/docker.sock" "$image-setup"
        /opt/frame-forge/scripts/setup_nvidia_local.sh --from-gui)
    if ! docker image inspect "$image-setup" >/dev/null 2>&1 && ! docker pull "$image-setup"; then
        echo "The Studio setup helper for $tag is unavailable. Continuing with existing models. Rerun setup after the helper is published." >&2
        return
    fi
    mkdir -p "$unit_dir" "$config"
    script=$config/nvidia-helper
    temp=$(mktemp "$config/.helper.XXXXXXXX")
    { echo '#!/usr/bin/env bash'; printf '%q ' "${helper[@]}"; printf '\nresult=$?\nprintf "\\nFRAME_FORGE_EXIT=%%d\\n" "$result"\nexit "$result"\n'; } > "$temp"
    mv -T -- "$temp" "$script"
    cat > "$unit_dir/frame-forge-models@.service" <<'UNIT'
[Unit]
Description=Frame Forge NVIDIA model setup

[Service]
ExecStart=/bin/bash "%E/frame-forge/installer/nvidia-helper"
StandardInput=socket
StandardOutput=socket
StandardError=inherit
UNIT
    cat > "$unit_dir/frame-forge-models.socket" <<'UNIT'
[Unit]
Description=Frame Forge NVIDIA model setup socket

[Socket]
ListenStream=%t/frame-forge-models.sock
SocketMode=0600
Accept=yes
MaxConnections=1

[Install]
WantedBy=sockets.target
UNIT
    systemctl --user daemon-reload
    systemctl --user enable --now frame-forge-models.socket
    add_mount "$host/frame-forge-models.sock" /run/frame-forge-models.sock
    envs+=(FRAME_FORGE_SETUP_SOCKET=/run/frame-forge-models.sock)
    echo "Enter your optional NGC key later in Models & Setup."
}

docker_settings() {
    local uid gid runtime host socket device group path dir
    uid=$(id -u); gid=$(id -g)
    runtime=/run/user/$uid
    host=${XDG_RUNTIME_DIR:-$runtime}
    user=$uid:$gid
    tmpfs=$runtime:mode=0700,uid=$uid,gid=$gid
    envs=("HOME=/state" "XDG_CONFIG_HOME=/state/config" "XDG_RUNTIME_DIR=$runtime"
        FRAME_FORGE_LOCAL_DIR=/state FRAME_FORGE_LOGS_DIR=/state/logs "FRAME_FORGE_VCAM_DEVICE=$camera")
    mounts=(); devices=(); groups=(); gpu_enabled=false
    # Keep container HOME separate from native files. Explicit mounts also
    # resolve legacy symlinks in the host filesystem before Docker sees them.
    mkdir -p -- "$data/container-state"
    add_mount "$data/container-state" /state
    for dir in config logs models nvidia presets samples; do
        # Older installations may keep individual directories outside the main bind.
        add_mount "$(realpath "$data/$dir")" "/state/$dir"
    done
    for device in /dev/video*; do
        [[ -c $device ]] || continue
        devices+=("$device")
        group=$(stat -c %g "$device")
        [[ " ${groups[*]} " == *" $group "* ]] || groups+=("$group")
    done
    [[ ! -d /dev/v4l/by-id ]] || add_mount /dev/v4l/by-id /dev/v4l/by-id ro
    socket=${WAYLAND_DISPLAY:-wayland-0}
    [[ $socket == /* ]] || socket=$host/$socket
    if [[ -S $socket ]]; then
        add_mount "$socket" "$runtime/wayland-0"
        envs+=(WAYLAND_DISPLAY=wayland-0 QT_QPA_PLATFORM=wayland)
    elif [[ -n ${DISPLAY:-} && -d /tmp/.X11-unix ]]; then
        add_mount /tmp/.X11-unix /tmp/.X11-unix ro
        envs+=("DISPLAY=$DISPLAY" QT_QPA_PLATFORM=xcb)
        path=${XAUTHORITY:-$HOME/.Xauthority}
        if [[ -f $path ]]; then
            add_mount "$path" /tmp/frame-forge.xauth ro
            envs+=(XAUTHORITY=/tmp/frame-forge.xauth)
        fi
    else
        die "No Wayland or X11 desktop connection found. Run the installer from a desktop terminal."
    fi
    for socket in pipewire-0 pulse/native; do
        if [[ -S $host/$socket ]]; then
            add_mount "$host/$socket" "$runtime/$socket"
            [[ $socket != pulse/native ]] || envs+=("PULSE_SERVER=unix:$runtime/$socket")
        fi
    done
    path=${XDG_CONFIG_HOME:-$HOME/.config}/kdeglobals
    [[ ! -f $path ]] || add_mount "$path" /state/config/kdeglobals ro

    configure_docker_gpu
}

configure_docker_gpu() {
    command -v nvidia-smi >/dev/null || return 0
    local uuid name capability choice=1 detected=""
    local -a supported=()
    while IFS=, read -r uuid name capability; do
        case ${capability// /} in
            7.5|8.6|8.9|12.0)
                supported+=("$uuid")
                name=${name# }
                detected+="${detected:+, }${name#NVIDIA }"
                printf 'Supported GPU %d:%s (compute capability%s)\n' "${#supported[@]}" "$name" "$capability" ;;
        esac
    done < <(nvidia-smi --query-gpu=uuid,name,compute_cap --format=csv,noheader 2>/dev/null)
    ((${#supported[@]})) || return 0
    printf '%s\n' "NVIDIA $detected detected — optional GPU access for Studio effects:" \
        "  • Effects:  Eye Contact, GPU Background, AI Relighting (downloadable inside the app with a free NGC key)" \
        "  • Requires: NVIDIA Container Toolkit on the host"
    yesno "Enable NVIDIA GPU access in Docker?" || return 0
    if ((${#supported[@]} > 1)); then
        ask "Which GPU should Frame Forge use? [1]"
        choice=${answer:-1}
        [[ $choice =~ ^[1-9][0-9]?$ ]] && ((choice <= ${#supported[@]})) || die "Invalid GPU selection."
    fi
    gpu_uuid=${supported[choice-1]}
    if ! docker run --rm --gpus "device=$gpu_uuid" --entrypoint nvidia-smi "$image" -L; then
        echo "Docker could not access the selected GPU. Continuing in CPU mode. Install the NVIDIA Container Toolkit to enable Studio effects." >&2
        return
    fi
    gpu_enabled=true
    envs+=(FRAME_FORGE_GPU_ID=0 PYTHONPATH=/state/nvidia/python312)
    echo "NGC key guide: https://github.com/$repo/blob/main/docs/ngc-key-setup.md"
    setup_gpu_helper
}

docker_args() {
    local item
    args=(--rm --init --network bridge --user "$user" --hostname "$(hostname)" --workdir /state --tmpfs "$tmpfs")
    for item in "${groups[@]}"; do args+=(--group-add "$item"); done
    for item in "${devices[@]}"; do args+=(--device "$item"); done
    for item in "${mounts[@]}"; do args+=(-v "$item"); done
    for item in "${envs[@]}"; do args+=(-e "$item"); done
    if $gpu_enabled; then args+=(--gpus "device=$gpu_uuid"); fi
}

yaml_string() {
    local val=${1//\$/\$\$}
    [[ $val != *$'\n'* && $val != *$'\r'* ]] || die "Compose settings must be single-line."
    printf "'%s'" "${val//\'/\'\'}"
}
yaml_list() {
    local name=$1 item
    shift
    (($#)) || return 0
    printf '    %s:\n' "$name"
    for item; do printf '      - '; yaml_string "$item"; printf '\n'; done
}
compose_files() {
    local folder=$1 tmp
    tmp=$(mktemp -d "$folder/.frame-forge.XXXXXXXX")
    compose_stage=$tmp
    printf 'FRAME_FORGE_IMAGE=%s\n' "$image" > "$tmp/.env"
    {
        cat <<'YAML'
name: frame-forge
services:
  frame-forge:
    image: "${FRAME_FORGE_IMAGE:?Set FRAME_FORGE_IMAGE in .env}"
    init: true
    network_mode: bridge
    working_dir: /state
YAML
        printf '    user: '; yaml_string "$user"; printf '\n    hostname: '; yaml_string "$(hostname)"; printf '\n'
        if $gpu_enabled; then
            printf '    deploy:\n      resources:\n        reservations:\n          devices:\n            - driver: nvidia\n              capabilities: [gpu]\n              device_ids: ['
            yaml_string "$gpu_uuid"; printf ']\n'
        fi
        yaml_list tmpfs "$tmpfs"
        yaml_list group_add "${groups[@]}"
        yaml_list devices "${devices[@]}"
        yaml_list volumes "${mounts[@]}"
        yaml_list environment "${envs[@]}"
    } > "$tmp/compose.yaml"
    local file
    if [[ -e $folder/.env ]]; then
        cp -- "$folder/.env" "$tmp/.env"
        if ! grep -Eq '^[[:space:]]*(export[[:space:]]+)?FRAME_FORGE_IMAGE=' "$tmp/.env"; then
            printf '\nFRAME_FORGE_IMAGE=%s\n' "$image" >> "$tmp/.env"
        fi
    fi
    if [[ -e $folder/compose.yaml ]] && ! cmp -s "$tmp/compose.yaml" "$folder/compose.yaml"; then
        yesno "Replace the existing $folder/compose.yaml with this computer's configuration?" || die "Existing Compose project retained."
    fi
    local compose=(docker compose --env-file "$tmp/.env" -f "$tmp/compose.yaml")
    "${compose[@]}" config -q
    "${compose[@]}" run --rm -T --no-deps --entrypoint sh frame-forge -ec "$device_check" sh "$camera" </dev/null ||
        die "Compose could not access $camera with the configured image and permissions."
    for file in .env compose.yaml; do
        cmp -s "$tmp/$file" "$folder/$file" || mv -T -- "$tmp/$file" "$folder/$file"
    done
    launch=(docker compose --project-directory "$folder" --env-file "$folder/.env" -f "$folder/compose.yaml" up)
}

docker_install() {
    local kind folder
    ask "Docker setup: [1] Compose project  [2] Print a docker run command"
    case "${answer,,}" in
        1|compose) kind=compose
            docker compose version >/dev/null 2>&1 || die "Install Docker Compose: https://docs.docker.com/compose/install/linux/"
            choose_dir "Folder for compose.yaml and .env:" "$base/compose"
            folder=$selected ;;
        2|run) kind=run ;;
        *) die "Select 1 or 2." ;;
    esac
    prepare_data
    docker_settings
    docker_args
    # Verify the selected image, including a user's Compose .env override.
    local device_check='test -c "$1" && test -w "$1" && v4l2-ctl -D -d "$1" >/dev/null'
    if [[ $kind == compose ]]; then
        compose_files "$folder"
    else
        docker run "${args[@]}" --entrypoint sh "$image" -ec "$device_check" sh "$camera" ||
            die "The container could not access $camera. Check the image, device and Docker permissions."
        launch=(docker run "${args[@]}" "$image")
    fi
    write_launcher
    echo "Frame Forge Docker setup is complete."
    show_first_start
}

main() {
    local usage="Usage: bash install.sh [--camera-only [/dev/videoN]]"
    if [[ ${1:-} == --camera-only ]]; then
        [[ $# -le 2 ]] || die "$usage"
        setup_camera "${2:-}"
        return
    fi
    [[ $EUID -ne 0 ]] || die "Run as your desktop user. The camera step requests sudo if needed."
    [[ $# == 0 ]] || die "$usage"
    echo "Desktop installs the native application. Docker keeps the application and its dependencies in a container."
    echo "Both include the camera preview, Image Tune and fault simulation without AI downloads."
    echo "Background Blur and Studio Dim can run on CPU with the optional Portable ONNX background model in Models & Setup. That download needs no NVIDIA GPU or key."
    ask "Install [1] Desktop or [2] Docker?"
    case "${answer,,}" in
        1|desktop) mode=desktop ;;
        2|docker) mode=docker
            check_docker || return 1 ;;
        *) die "Select 1 or 2." ;;
    esac
    mkdir -p -- "$config"
    exec {lock_fd}>"$config/install.lock"
    flock "$lock_fd"
    setup_camera
    release_tag
    scratch=$(mktemp -d)
    trap 'rm -rf -- "$scratch"; if [[ -n ${staged_release:-} ]]; then rm -rf -- "$staged_release"; fi; if [[ -n ${compose_stage:-} ]]; then rm -rf -- "$compose_stage"; fi' EXIT
    if [[ $mode == desktop ]]; then native_install; else docker_install; fi
}

# At top level BASH_SOURCE is empty for a script streamed to Bash.
# Keep stdin available for scripted answers when running a saved install.sh.
if [[ -z ${BASH_SOURCE[0]:-} && ! -t 0 ]]; then
    { exec {tty_fd}<>/dev/tty; } 2>/dev/null || die "Run this command from a terminal on the Linux host."
    main "$@" <&"$tty_fd"
else
    main "$@"
fi
