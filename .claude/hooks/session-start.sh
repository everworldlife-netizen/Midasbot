#!/bin/bash
set -euo pipefail

# Only run in remote (Claude Code on the web) environments
if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

# ── SSH Key Setup ────────────────────────────────────────────────────────────
if [ -n "${SSH_PRIVATE_KEY:-}" ]; then
  mkdir -p "$HOME/.ssh"
  chmod 700 "$HOME/.ssh"

  printf '%s\n' "$SSH_PRIVATE_KEY" > "$HOME/.ssh/id_rsa"
  chmod 600 "$HOME/.ssh/id_rsa"

  # Avoid strict host-key checking for common hosts
  cat >> "$HOME/.ssh/config" << 'EOF'
Host *
  StrictHostKeyChecking accept-new
  IdentityFile ~/.ssh/id_rsa
EOF
  chmod 600 "$HOME/.ssh/config"

  echo "SSH key installed."
else
  echo "Warning: SSH_PRIVATE_KEY env var not set — skipping SSH key setup."
fi

# ── Python Dependencies ──────────────────────────────────────────────────────
pip install --quiet -r "$CLAUDE_PROJECT_DIR/requirements.txt"
echo "Python dependencies installed."
