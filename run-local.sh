#!/usr/bin/env bash
# ==============================================================================
# 🎲 Boardgame Café Management System — Local Runner (Without Docker)
# اجرای محلی سامانه مدیریت کافه بردگیم بدون داکر
# ==============================================================================
# Thin wrapper kept for backwards compatibility. The single source of truth is
# local.sh, so the two copies can no longer drift apart.
set -e
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/local.sh" "$@"
