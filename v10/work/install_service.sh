#!/bin/bash
# install_service.sh : OPTIONAL. Start the dashboard by itself when you log in, and again if it stops.
#   macOS: a LaunchAgent (~/Library/LaunchAgents/<label>.plist)      Linux: a systemd user service (~/.config/systemd/user/<label>.service)
# Without it, start the dashboard by hand: python3 v10/work/serve.py
#   bash v10/work/install_service.sh [--port 8765] [--label local.own-everything.dashboard] [--python /usr/bin/python3] [--no-lan]
#   bash v10/work/install_service.sh --print        shows the file and the commands, changes nothing
#   bash v10/work/install_service.sh --uninstall    stops it and removes the file
# It refuses to install while something already answers on the port (another dashboard, or a service started another way). The log goes to
# the data folder (v10/work/data/serve.log, or BOARD_WORK_DATA). The service sees the local settings file (~/Own-Everything-local/config.env).
set -euo pipefail
PORT=8765; LABEL=local.own-everything.dashboard; PY=""; MODE=install; LAN=""
while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT=${2:?--port needs a number}; shift 2;;
    --label) LABEL=${2:?--label needs a name}; shift 2;;
    --python) PY=${2:?--python needs a path}; shift 2;;
    --no-lan) LAN=--no-lan; shift;;
    --print) MODE=print; shift;;
    --uninstall) MODE=uninstall; shift;;
    -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0;;
    *) echo "unknown option: $1 (see --help)"; exit 2;;
  esac
done
[[ "$PORT" =~ ^[0-9]{2,5}$ ]] || { echo "--port: a number"; exit 2; }
[[ "$LABEL" =~ ^[A-Za-z0-9._-]{3,80}$ ]] || { echo "--label: letters, digits, . _ -"; exit 2; }
REPO=$(cd "$(dirname "$0")/../.." && pwd -P)
PY=${PY:-$(command -v python3 || true)}
[ -n "$PY" ] && [ -x "$PY" ] || { echo "no python3 found (the dashboard needs Python 3.9 or newer; --python chooses one)"; exit 2; }
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' || { echo "$PY is older than Python 3.9"; exit 2; }
DATA=${BOARD_WORK_DATA:-$REPO/v10/work/data}
SERVE="$REPO/v10/work/serve.py"
busy() { if command -v lsof >/dev/null 2>&1; then lsof -nP -iTCP:"$PORT" -sTCP:LISTEN 2>/dev/null | tail -n +2; else (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null && echo "something answers on 127.0.0.1:$PORT"; fi; }
xml() { printf '%s' "$1" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'; }

if [ "$(uname -s)" = Darwin ]; then
  FILE="$HOME/Library/LaunchAgents/$LABEL.plist"
  ARGS="    <string>$(xml "$PY")</string>
    <string>$(xml "$SERVE")</string>
    <string>--no-browser</string>
    <string>--port</string>
    <string>$PORT</string>"
  [ -n "$LAN" ] && ARGS="$ARGS
    <string>--no-lan</string>"
  BODY="<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" \"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">
<plist version=\"1.0\">
<dict>
  <key>Label</key><string>$(xml "$LABEL")</string>
  <key>ProgramArguments</key>
  <array>
$ARGS
  </array>
  <key>WorkingDirectory</key><string>$(xml "$REPO")</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$(xml "$DATA/serve.log")</string>
  <key>StandardErrorPath</key><string>$(xml "$DATA/serve.log")</string>
</dict>
</plist>"
  START="launchctl bootstrap gui/$(id -u) '$FILE'"
  STOP="launchctl bootout gui/$(id -u)/$LABEL"
else
  FILE="$HOME/.config/systemd/user/$LABEL.service"
  BODY="[Unit]
Description=Own Everything dashboard (http://127.0.0.1:$PORT/)

[Service]
WorkingDirectory=$REPO
ExecStart=\"$PY\" \"$SERVE\" --no-browser --port $PORT $LAN
Restart=on-failure
# (15 Dec) a stop sends SIGTERM to the dashboard alone: its close stops the agents' turns at a safe point and ends what they started; whatever is still there after it is killed
KillMode=mixed
TimeoutStopSec=15
StandardOutput=append:$DATA/serve.log
StandardError=append:$DATA/serve.log

[Install]
WantedBy=default.target"
  START="systemctl --user daemon-reload && systemctl --user enable --now '$LABEL.service'"
  STOP="systemctl --user disable --now '$LABEL.service'"
fi

case "$MODE" in
  print)
    echo "# $FILE"; echo "$BODY"; echo; echo "# start: $START"; echo "# stop:  $STOP"; echo "# then open http://127.0.0.1:$PORT/";;
  uninstall)
    [ -f "$FILE" ] || { echo "not installed: no $FILE"; exit 0; }
    eval "$STOP" || true; rm -f "$FILE"; echo "removed $FILE";;
  install)
    [ -f "$FILE" ] && { echo "already installed: $FILE (--uninstall first to change it)"; exit 1; }
    b=$(busy); [ -z "$b" ] || { echo "REFUSED: port $PORT is in use:"; echo "$b"; echo "(another dashboard? --port chooses another one)"; exit 1; }
    mkdir -p "$(dirname "$FILE")" "$DATA"; printf '%s\n' "$BODY" > "$FILE"
    eval "$START"; echo "installed $FILE: the dashboard starts at login. Open http://127.0.0.1:$PORT/ · log: $DATA/serve.log";;
esac
