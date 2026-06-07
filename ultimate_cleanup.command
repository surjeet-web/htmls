#!/bin/bash

echo "⚡ Ultimate System Cleanup Starting..."

# Kill heavy apps
echo "🔪 Killing heavy apps..."
killall -9 "Google Chrome" 2>/dev/null
killall -9 "Code" 2>/dev/null
killall -9 "Slack" 2>/dev/null
killall -9 "Discord" 2>/dev/null
killall -9 "Docker" 2>/dev/null
killall -9 "node" 2>/dev/null

# Kill all user processes except this script
echo "💣 Killing all user processes..."
for pid in $(ps -u $USER -o pid=); do
  if [ "$pid" != "$$" ]; then
    kill -9 $pid 2>/dev/null
  fi
done

# Free RAM
echo "🧹 Purging RAM..."
sudo purge

echo "✅ Cleanup Complete!"
sleep 2
