#!/bin/sh
# Install the WhatsApp skill and its macOS shortcut.
#
#   ./install.sh                 installs into ~/.claude/skills/whatsapp
#   ./install.sh <skills dir>    installs into <skills dir>/whatsapp
#
# Set ZAP_SHORTCUT to use a shortcut name other than "WhatsApp Send (zap)".
set -eu

here=$(cd "$(dirname "$0")" && pwd)
skills=${1:-"$HOME/.claude/skills"}
dest="$skills/whatsapp"
name=${ZAP_SHORTCUT:-"WhatsApp Send (zap)"}
store="$HOME/Library/Group Containers/group.net.whatsapp.WhatsApp.shared"

fail() { echo "error: $*" >&2; exit 1; }

[ "$(uname)" = Darwin ] || fail "macOS only."
command -v shortcuts >/dev/null || fail "the 'shortcuts' command is missing (needs macOS 12 or later)."
command -v python3 >/dev/null || fail "python3 is missing (try: xcode-select --install)."
[ -d "$store" ] || fail "WhatsApp Desktop data not found. Install the native WhatsApp app for Mac, sign in, and run this again."

if [ -e "$dest" ]; then
  printf '%s already exists. Replace it? [y/N] ' "$dest"
  read -r answer
  case $answer in y|Y) rm -rf "$dest" ;; *) fail "aborted." ;; esac
fi
mkdir -p "$skills"
cp -R "$here/skills/whatsapp" "$dest"
find "$dest" -name __pycache__ -prune -exec rm -rf {} +
echo "Skill installed in $dest"

if shortcuts list | grep -Fxq "$name"; then
  echo "Shortcut \"$name\" is already installed."
else
  tmp=$(mktemp -d)
  path=$(ZAP_SHORTCUT="$name" python3 -I "$dest/scripts/build_shortcut.py" "$tmp")
  open "$path"
  echo "Shortcuts is open: click \"Add Shortcut\". Waiting..."
  i=0
  until shortcuts list | grep -Fxq "$name"; do
    i=$((i + 1)); [ $i -gt 90 ] && fail "the shortcut was not added. Open $path and click \"Add Shortcut\"."
    sleep 2
  done
  echo "Shortcut \"$name\" installed."
fi

echo
echo "Checking read access to WhatsApp's local data (macOS may ask for permission)..."
if python3 -I "$dest/scripts/wa.py" chats --limit 1 >/dev/null; then
  echo "OK. Try: python3 -I \"$dest/scripts/wa.py\" chats"
else
  echo "Read failed. Allow your terminal app under System Settings > Privacy & Security > Full Disk Access, then try again." >&2
fi
