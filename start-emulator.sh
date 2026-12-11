#!/bin/bash
# Cloud Phone - Start Emulator Script

set -e

# emulator binary is not on PATH in the base image
export PATH="/opt/android-sdk/emulator:${PATH}"

echo "🚀 Starting Android emulator..."

# Source environment
# (do NOT source /etc/environment: it overwrites PATH and hides the Android SDK tools)

# Set defaults
SCREEN_RESOLUTION="${SCREEN_RESOLUTION:-1280x720}"
SCREEN_DENSITY="${SCREEN_DENSITY:-240}"
RAM_SIZE="${RAM_SIZE:-4096}"
ROOT_ENABLED="${ROOT_ENABLED:-true}"
BOOT_TIMEOUT="${BOOT_TIMEOUT:-600}"

# Build emulator command (windowed on the virtual X display for VNC)
EMULATOR_CMD="emulator -avd android -no-audio"

# Add resolution
WIDTH=$(echo $SCREEN_RESOLUTION | cut -d'x' -f1)
HEIGHT=$(echo $SCREEN_RESOLUTION | cut -d'x' -f2)
EMULATOR_CMD="$EMULATOR_CMD -skin ${WIDTH}x${HEIGHT}"

# Start a virtual X display and a VNC server on it before the emulator
XVFB_W=$((WIDTH + 160))
XVFB_H=$((HEIGHT + 160))
echo "🖥️ Starting virtual display ${XVFB_W}x${XVFB_H} and VNC..."
pgrep -f "Xvfb :99" >/dev/null || Xvfb :99 -screen 0 ${XVFB_W}x${XVFB_H}x24 &
export DISPLAY=:99
sleep 2
pgrep -f "x11vnc -display :99" >/dev/null || x11vnc -display :99 -forever -shared -nopw -rfbport 6080 -quiet &

# Remove stale AVD locks left behind by a previous crashed/killed emulator
rm -f /data/android.avd/*.lock /data/android.avd/hardware-qemu.ini.lock 2>/dev/null || true


# Add memory (emulator expects MB)
EMULATOR_CMD="$EMULATOR_CMD -memory $RAM_SIZE"

# Add density
EMULATOR_CMD="$EMULATOR_CMD -dpi-device $SCREEN_DENSITY -fixed-scale -no-nested-warnings -no-metrics"

# Enable KVM if available
if [ -e /dev/kvm ]; then
    echo "⚡ KVM acceleration enabled"
    EMULATOR_CMD="$EMULATOR_CMD -accel on -gpu swiftshader_indirect"
else
    echo "⚠️ KVM not available, using software rendering"
    EMULATOR_CMD="$EMULATOR_CMD -gpu swiftshader_indirect -accel off"
fi

# Add root access (google_apis images are rootable via `adb root`)
if [ "${ROOT_ENABLED}" = "true" ]; then
    EMULATOR_CMD="$EMULATOR_CMD -writable-system"
fi

# Add custom arguments
if [ -n "${EMULATOR_ARGS}" ]; then
    EMULATOR_CMD="$EMULATOR_CMD ${EMULATOR_ARGS}"
fi

# Start ADB server and expose it on the compose network for the web UI (port 5038)
adb start-server
socat TCP-LISTEN:5038,fork,reuseaddr TCP:127.0.0.1:5037 &

# Start emulator in background
echo "📱 Launching emulator with: $EMULATOR_CMD"
$EMULATOR_CMD &

# Dismiss the emulator's informational warning dialog so it does not cover the screen in VNC
( sleep 20
  for w in $(DISPLAY=:99 xdotool search --name "Compatibility Warnings" 2>/dev/null); do
      DISPLAY=:99 xdotool windowunmap "$w" 2>/dev/null
  done ) &

# Wait for emulator to boot
echo "⏳ Waiting for emulator to boot (timeout: ${BOOT_TIMEOUT}s)..."
TIMEOUT=$BOOT_TIMEOUT
while [ $TIMEOUT -gt 0 ]; do
    # Check if emulator is booted
    BOOT_COMPLETE=$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')
    if [ "$BOOT_COMPLETE" = "1" ]; then
        echo "✅ Emulator booted successfully!"
        break
    fi
    sleep 5
    TIMEOUT=$((TIMEOUT - 5))
    echo "⏳ Still booting... ($((TIMEOUT/60))m remaining)"
done

if [ $TIMEOUT -le 0 ]; then
    echo "❌ Emulator failed to boot within timeout"
    exit 1
fi

# Post-boot setup
echo "🔧 Running post-boot setup..."

# Disable animations for better performance
adb shell settings put global window_animation_scale 0.0
adb shell settings put global transition_animation_scale 0.0
adb shell settings put global animator_duration_scale 0.0

# Set screen timeout to never
adb shell settings put system screen_off_timeout 2147483647

# Disable lock screen
adb shell settings put secure lockscreen.disabled 1

# Enable USB debugging
adb shell settings put global adb_enabled 1

# Install custom APKs
if [ -d /extras/apks ] && [ "$(ls -A /extras/apks/*.apk 2>/dev/null)" ]; then
    echo "📦 Installing custom APKs..."
    for apk in /extras/apks/*.apk; do
        echo "  Installing $(basename $apk)..."
        adb install -r "$apk" 2>/dev/null || echo "  ⚠️ Failed to install $(basename $apk)"
    done
fi

# Enable VNC for fallback access (Xvfb + x11vnc already started above)

echo "✅ Cloud Phone is ready!"
echo "  Web Interface: http://localhost:8000"
echo "  ADB: adb connect localhost:5555"
echo "  VNC: vnc://localhost:6080"

# Keep script running
wait
