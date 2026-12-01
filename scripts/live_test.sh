#!/usr/bin/env bash
# Gefuehrter Funktionstest fuer die Frame-Forge Desktop-GUI (ohne doppeltes Kamera-Oeffnen).
#
# Standardmodus (GUI, eine einzige Instanz):
#   ./scripts/live_test.sh                    # Startet GUI im Sample-Loop (falls Clip vorhanden) mit "Normal Meeting"
#   ./scripts/live_test.sh --vcam-viewer      # Oeffnet zusaetzlich ffplay auf /dev/video10 sobald Activate aktiv ist
#   ./scripts/live_test.sh --source camera    # Erzwingt Start direkt auf physischer Live-Kamera
#   ./scripts/live_test.sh --print-guide      # Druckt nur die Prüfanleitung ohne App-Start
#
# Optionaler Headless-Modus (wie bisher fuer reine CLI-/VCam-Checks):
#   ./scripts/live_test.sh --headless [--no-player] [--preset "Fancy Eyes"]

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

MODE="gui"
PRESET=""
SOURCE_MODE=""
SAMPLE_FILE=""
OPEN_VIEWER=0
HEADLESS_PLAYER=1
PRINT_ONLY=0
AUTO_ACTIVATE=0
EXTRA_ARGS=()

usage() {
    cat <<'EOF'
Usage: ./scripts/live_test.sh [options] [PRESET_NAME]

Options:
  --gui                  Launch guided Desktop GUI test (default; never double-opens camera)
  --vcam-viewer          Auto-open ffplay on /dev/video10 once virtual camera is activated
  --source MODE          Initial input source: sample_loop or camera (default: sample_loop if sample exists)
  --sample-file PATH     Explicit sample clip path for sample_loop
  --preset NAME          Initial preset (default: "Normal Meeting" in GUI mode, "Fancy Eyes" in --headless)
  --activate             Activate /dev/video10 immediately on startup
  --print-guide          Print the guided checklist and exit without starting frame-forge
  --headless             Run legacy headless virtual-camera pipeline instead of Desktop GUI
  --no-player            In --headless mode, do not open ffplay on /dev/video10
  -h, --help             Show this help text
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --gui)
            MODE="gui"
            shift
            ;;
        --headless)
            MODE="headless"
            shift
            ;;
        --vcam-viewer)
            OPEN_VIEWER=1
            shift
            ;;
        --no-player)
            HEADLESS_PLAYER=0
            OPEN_VIEWER=0
            shift
            ;;
        --print-guide)
            PRINT_ONLY=1
            shift
            ;;
        --activate)
            AUTO_ACTIVATE=1
            shift
            ;;
        --source)
            SOURCE_MODE="${2:?Missing source mode after --source}"
            shift 2
            ;;
        --sample-file)
            SAMPLE_FILE="${2:?Missing path after --sample-file}"
            shift 2
            ;;
        --preset)
            PRESET="${2:?Missing preset name after --preset}"
            shift 2
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        --*)
            EXTRA_ARGS+=("$1")
            shift
            ;;
        *)
            PRESET="$1"
            shift
            ;;
    esac
done

LOCAL_DIR="${FRAME_FORGE_LOCAL_DIR:-${REPO_ROOT}/local}"
if [[ "$LOCAL_DIR" != /* ]]; then
    LOCAL_DIR="${REPO_ROOT}/${LOCAL_DIR}"
fi
LOGS_DIR="${FRAME_FORGE_LOGS_DIR:-${REPO_ROOT}/logs}"
if [[ "$LOGS_DIR" != /* ]]; then
    LOGS_DIR="${REPO_ROOT}/${LOGS_DIR}"
fi
VCAM_DEV="${FRAME_FORGE_VCAM_DEVICE:-/dev/video10}"
SAMPLES_DIR="${LOCAL_DIR}/samples"

DETECTED_SAMPLE=""
if [[ -n "$SAMPLE_FILE" ]]; then
    DETECTED_SAMPLE="$SAMPLE_FILE"
elif [[ -f "${SAMPLES_DIR}/sample.mp4" ]]; then
    DETECTED_SAMPLE="${SAMPLES_DIR}/sample.mp4"
elif [[ -d "$SAMPLES_DIR" ]]; then
    while IFS= read -r candidate; do
        DETECTED_SAMPLE="$candidate"
        break
    done < <(find "$SAMPLES_DIR" -maxdepth 1 -type f \( -iname '*.mp4' -o -iname '*.mkv' -o -iname '*.mov' -o -iname '*.avi' -o -iname '*.webm' \) ! -name '.*' | sort)
fi

if [[ -z "$PRESET" ]]; then
    if [[ "$MODE" == "headless" ]]; then
        PRESET="Fancy Eyes"
    else
        PRESET="Normal Meeting"
    fi
fi

if [[ -z "$SOURCE_MODE" ]]; then
    if [[ "$MODE" == "headless" ]]; then
        SOURCE_MODE="camera"
    elif [[ -n "$DETECTED_SAMPLE" ]]; then
        SOURCE_MODE="sample_loop"
    else
        SOURCE_MODE="camera"
    fi
fi

STAMP="$(date +%Y%m%d-%H%M%S-%6N)"
SESSION_LOG="${LOGS_DIR}/session-${STAMP}-p$$.log"
LATEST_LOG="${LOGS_DIR}/latest.log"

print_gui_guide() {
    local sample_hint
    if [[ -n "$DETECTED_SAMPLE" ]]; then
        sample_hint="Vorhandener Clip erkannt (${DETECTED_SAMPLE}); bestehende Clips & Presets bleiben unveraendert."
    else
        sample_hint="Noch kein Clip in ${SAMPLES_DIR}; in Schritt 1 erst 'Record 10s Sample' klicken und auf 'Sample Loop' wechseln."
    fi

    cat <<EOF
================================================================================
 Frame Forge — Gefuehrter Desktop-GUI-Funktionstest (PLAYBOOK.md)
================================================================================
 Sitzungslog (dieser Lauf): ${SESSION_LOG}
 Aktiver Symlink:           ${LATEST_LOG}
 Start-Konfiguration:       source=${SOURCE_MODE} | preset='${PRESET}' | vcam=${VCAM_DEV}
 Hinweis Sample-Bibliothek: ${sample_hint}
================================================================================

 [1/5] SAMPLE (Referenz-Loop & Vorschau-Umschalter)
   - Aktion:        Pruefen, dass 'Input source = Sample Loop' und 'Preset = Normal Meeting' aktiv sind
                    (falls leer: 'Record 10s Sample' -> 'Sample Loop'; optional 'Choose clips...').
                    'Preview' kurz 'Effect Preview' <-> 'Raw Source' umschalten.
   - Erwartet:      Fluessige Schleife (~30.0 FPS, 1920x1080, kein graues Bild, 'VCam inactive').
   - Beobachtung:   GUI-Vorschaufenster links + Statuszeile oben.
   - Log-Nachweis:  ${SESSION_LOG}
                    -> "Session started: ... source=${SOURCE_MODE} preset='${PRESET}'"
                    -> "Opened sample loop ... (30.00 FPS)"

 [2/5] KAPUTT (Fault-Simulation & Raw/Effect-Trennung)
   - Aktion:        Tab 'Effects' -> 'Fault simulation (Kaputt)' an, Modi 'freeze_glitch',
                    'heavy_pixelation', 'artifact_storm' testen; 'Preview' kurz auf 'Raw Source'
                    und zurueck auf 'Effect Preview'; danach 'Fault simulation (Kaputt)' wieder aus.
   - Erwartet:      Sofortige Bildstoerung in 'Effect Preview' (0 ms), sauberes Rohbild in 'Raw Source',
                    nach Abschalten sofort wieder klares Originalbild.
   - Beobachtung:   GUI-Vorschaufenster ('Effect Preview' vs. 'Raw Source').
   - Log-Nachweis:  ${SESSION_LOG} (kein Quell-Reconnect, keine Exceptions).

 [3/5] CROP (Stage-1 Pre-Crop Editor, Feinverschiebung & Reset)
   - Aktion:        'Edit Crop' aktivieren -> Rechteck ziehen, innen verschieben, Kante/Ecke skalieren,
                    Pfeiltasten (2 px / Shift+Pfeil 10 px) testen -> 'Edit Crop' beenden -> 'Reset Crop'.
   - Erwartet:      Waehrend 'Edit Crop' automatische 'Raw Source'-Ansicht mit Rahmen, Griffen & Abdunklung;
                    danach gecropptes Bild in 'Effect Preview' (gerade WxH); 'Reset Crop' -> 1920x1080.
   - Beobachtung:   GUI-Vorschaufenster + Tab 'Effects' -> 'Crop rectangle'.
   - Log-Nachweis:  ${SESSION_LOG} (kein Traceback, kein Stream-Unterbruch).

 [4/5] EYE CONTACT (RTX AR SDK GazeRedirection auf Gesichts-Abschnitt)
   - Aktion:        Gesichts-Clip im Loop nutzen (Referenz sample.mp4 ab ~Sek. 5 / Frame 152 oder eigener Clip),
                    'Only while I am speaking (Mic Gate)' AUS lassen, 'Eye Contact' AN,
                    'Eye Contact strength' 0% <-> 100% vergleichen.
   - Erwartet:      Status 'Eye SDK ready' (~2-13 ms GPU); Pupillen richten sich bei 100% sichtbar zur
                    Kamera aus und kehren bei 0% / 'Raw Source' zum Originalblick zurueck.
   - Beobachtung:   GUI-Vorschaufenster + Statuszeile oben ('Eye ready · Blur ready · Relight ready').
   - Log-Nachweis:  ${SESSION_LOG}
                    -> "Loaded native NVIDIA AR SDK GazeRedirection on GPU 0"

 [4b] STUDIO DIM, AI RELIGHTING & VORHER/NACHHER (RTX VideoFX + Image Tune)
   - Aktion:        Tab 'Effects' -> 'Background mode = Studio Dim'; Tab 'Lighting & Color' ->
                    'Enable AI Video Relighting' (HDRI, Relight mix, Light angle) + 'Image Tune' testen;
                    oben 'Preview = Split Before / After' (Trennlinie ziehen) oder 'Hold: Before' halten.
   - Erwartet:      Direkter 1:1 Vorher/Nachher-Vergleich in der GUI ohne Unterbrechung auf ${VCAM_DEV}.

 [5/5] VCAM ('Activate' auf ${VCAM_DEV} & externer Consumer)
   - Aktion:        Oben links 'Activate' klicken; in zweitem Terminal pruefen:
                    ffplay -f v4l2 -framerate 30 -video_size 1920x1080 ${VCAM_DEV}
                    Waehrend ffplay laeuft kurz 'Kaputt' oder 'Crop' schalten; danach 'Deactivate'.
   - Erwartet:      Status 'VCam ACTIVE'; ffplay zeigt denselben 1920x1080@30-Stream wie 'Effect Preview'
                    ohne Stream-Abbruch ('Preview = Raw Source' aendert nur die lokale GUI-Ansicht).
   - Beobachtung:   Externes ffplay-Fenster (bzw. Browser/Zoom) + GUI-Statuszeile.
   - Log-Nachweis:  ${SESSION_LOG}
                    -> "Opened virtual camera sink ${VCAM_DEV} (1920x1080 YUYV422)"
                    -> "Activated virtual camera output on ${VCAM_DEV}"

 -------------------------------------------------------------------------------
 Spaetere manuelle Hardware-Schritte (separat nach dem Basisdurchlauf):
   [Manuell A] Live-V4L2: 'Input source = Live Camera' -> Tab 'Camera (V4L2)' ->
               'Apply 30 FPS Profile' (auto_exposure=1, exposure=175, focus<=850).
               Log: "Source changed: 'sample_loop' -> 'camera'" in ${SESSION_LOG}
   [Manuell B] Mic-Gate (optional, bisher ungetestet): 'Eye Contact' + 'Mic Gate' an,
               Stille vs. Sprache um -38 dB ('quiet' <-> 'SPEAKING' im Tab 'Effects').
   [Manuell C] Physischer USB-Abziehtest (ZULETZT als eigener Lauf, offener Punkt BL-0008):
               Watchdog im Tab 'Camera (V4L2)' gezielt aus/an -> Log ${SESSION_LOG}
               zeigt "USB watchdog state changed: ..."; bei Crash sichern via:
               cp "${SESSION_LOG}" "${LOGS_DIR}/crash-usb-manual.log"
================================================================================
EOF
}

if [[ "$PRINT_ONLY" -eq 1 ]]; then
    print_gui_guide
    exit 0
fi

mkdir -p "$LOGS_DIR"
export _FRAME_FORGE_SESSION_LOG="$SESSION_LOG"

FF_PID=""
VIEWER_PID=""

cleanup() {
    if [[ -n "$VIEWER_PID" ]] && kill -0 "$VIEWER_PID" 2>/dev/null; then
        kill -TERM "$VIEWER_PID" 2>/dev/null || true
        wait "$VIEWER_PID" 2>/dev/null || true
    fi
    if [[ -n "$FF_PID" ]] && kill -0 "$FF_PID" 2>/dev/null; then
        kill -TERM "$FF_PID" 2>/dev/null || true
        wait "$FF_PID" 2>/dev/null || true
    fi
    if [[ -f "$SESSION_LOG" ]]; then
        echo "[live_test] Sitzungslog dieses Laufs: ${SESSION_LOG}"
    fi
}
trap cleanup INT TERM EXIT

CMD=(uv run frame-forge --source "$SOURCE_MODE" --preset "$PRESET")
if [[ -n "$SAMPLE_FILE" ]]; then
    CMD+=(--sample-file "$SAMPLE_FILE")
fi
if [[ "$AUTO_ACTIVATE" -eq 1 ]]; then
    CMD+=(--activate)
fi

if [[ "$MODE" == "headless" ]]; then
    echo "[live_test] Headless-Modus (preset='${PRESET}', source='${SOURCE_MODE}', vcam='${VCAM_DEV}', log='${SESSION_LOG}')..."
    CMD+=(--headless --usb-watchdog)
    if [[ "$AUTO_ACTIVATE" -eq 0 ]]; then
        CMD+=(--activate)
    fi
    CMD+=("${EXTRA_ARGS[@]}")
    "${CMD[@]}" &
    FF_PID=$!

    for _ in {1..30}; do
        if ! kill -0 "$FF_PID" 2>/dev/null; then
            wait "$FF_PID"
            exit $?
        fi
        if command -v fuser >/dev/null 2>&1 && fuser "$VCAM_DEV" >/dev/null 2>&1; then
            break
        fi
        sleep 0.1
    done

    if [[ "$HEADLESS_PLAYER" -eq 0 ]] || ! command -v ffplay >/dev/null 2>&1; then
        echo "[live_test] Virtual camera active on ${VCAM_DEV}. Press Ctrl+C to stop."
        wait "$FF_PID"
        exit 0
    fi

    sleep 0.4
    ffplay \
        -loglevel warning \
        -window_title "Frame Forge Headless Test — ${PRESET} (${VCAM_DEV})" \
        -f v4l2 \
        -framerate 30 \
        -video_size 1920x1080 \
        "$VCAM_DEV"
    exit 0
fi

print_gui_guide
CMD+=("${EXTRA_ARGS[@]}")

if [[ "$OPEN_VIEWER" -eq 1 ]] && command -v ffplay >/dev/null 2>&1; then
    "${CMD[@]}" &
    FF_PID=$!
    (
        while kill -0 "$FF_PID" 2>/dev/null; do
            if command -v fuser >/dev/null 2>&1 && fuser "$VCAM_DEV" >/dev/null 2>&1; then
                sleep 0.3
                ffplay \
                    -loglevel warning \
                    -window_title "Frame Forge VCam Consumer — ${VCAM_DEV}" \
                    -f v4l2 \
                    -framerate 30 \
                    -video_size 1920x1080 \
                    "$VCAM_DEV" >/dev/null 2>&1 || true
                break
            fi
            sleep 0.25
        done
    ) &
    VIEWER_PID=$!
    wait "$FF_PID"
    exit $?
fi

"${CMD[@]}" &
FF_PID=$!
wait "$FF_PID"
