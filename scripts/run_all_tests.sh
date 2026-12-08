#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

echo "=== 1. Running Backend Pytest Suite (isolated event_registration_test_db) ==="
backend/.venv/bin/pytest -c backend/pytest.ini -v backend/tests

echo "=== 2. Running Frontend Vitest Suite ==="
npm --prefix frontend test

echo "=== 3. Running Frontend Production Build ==="
npm --prefix frontend run build

echo "=== All automated suites completed successfully ==="
