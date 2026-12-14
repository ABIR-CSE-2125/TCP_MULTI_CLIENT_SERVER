#!/bin/bash

set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

MODE="${1:-production}"
shift || true

echo "Building TCP Server ($MODE)..."
make "$MODE"

case "$MODE" in
    production)
        echo "Starting TCP Server (Production Mode)..."
        exec ./build/tcp_server.exe "$@"
        ;;

    validation)
        echo "Starting TCP Server (Validation Mode)..."
        exec ./build/tcp_validation.exe "$@"
        ;;

    *)
        echo "Usage: $0 [production|validation] [validation-arguments]"
        exit 1
        ;;
esac
