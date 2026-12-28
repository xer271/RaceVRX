#!/usr/bin/env bash
# Removes RaceVRX from Linux: the service or menu entry, /opt/racevrx, the udev rule and the driver blacklist.
# Your settings stay in ~/.local/share/racevrx (delete that folder too for a clean slate).
#   bash /opt/racevrx/uninstall.sh      (or: bash linux/uninstall.sh from the source folder)
set -u
if [ "$(id -un)" = root ]; then
  echo "Run this as your normal user (not with sudo): it asks for your password when it needs it."
  exit 1
fi
echo "Removing RaceVRX..."
if systemctl list-unit-files racevrx.service >/dev/null 2>&1; then
  sudo systemctl disable --now racevrx 2>/dev/null || true
  sudo rm -f /etc/systemd/system/racevrx.service
  sudo systemctl daemon-reload
fi
pkill -x racevrx 2>/dev/null && sleep 2   # the app, if it is open
sudo rm -f /etc/udev/rules.d/60-racevrx-rtl8812bu.rules /etc/modprobe.d/racevrx-blacklist.conf
sudo rm -f /usr/share/applications/racevrx.desktop /etc/security/limits.d/90-racevrx.conf
sudo udevadm control --reload-rules 2>/dev/null || true
sudo rm -rf /opt/racevrx
echo "Done. Settings kept in ~/.local/share/racevrx."
echo "The adapters work as Wi-Fi cards again after they are unplugged and plugged back in (or after a restart)."
