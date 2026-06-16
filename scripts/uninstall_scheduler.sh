#!/usr/bin/env bash
set -euo pipefail

LABEL="com.cn-stock-analyzer.daily-export"
PLIST_PATH="$HOME/Library/LaunchAgents/${LABEL}.plist"

launchctl bootout "gui/$(id -u)/${LABEL}" 2>/dev/null || true
rm -f "$PLIST_PATH"

echo "Scheduled export removed."
