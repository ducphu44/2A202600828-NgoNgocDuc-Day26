#!/bin/bash

# Determine directory of this script
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"

# Resolve python binary path
PYTHON_BIN=$(which python3 || which python)

if [ -z "$PYTHON_BIN" ]; then
  echo "Error: Python was not found in your PATH."
  exit 1
fi

echo "Detected Python at: $PYTHON_BIN"
echo "Exposing MCP Server from: $DIR/mcp_server.py"
echo "Starting Model Context Protocol (MCP) Inspector..."

# Ensure local npm cache directory
mkdir -p "$DIR/.npm-cache"

# Start the inspector
NPM_CONFIG_CACHE="$DIR/.npm-cache" npx -y @modelcontextprotocol/inspector "$PYTHON_BIN" "$DIR/mcp_server.py"
