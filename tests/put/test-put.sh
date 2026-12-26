#!/bin/bash
# Runs the Put mock-backend tests. No root, no btrfs (test-skip.py: PUT_BTRFS_DIR=DIR adds a real run). SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
python3 -B "$here/test-put.py" "$@" || exit 1
exec python3 -B "$here/test-skip.py"
