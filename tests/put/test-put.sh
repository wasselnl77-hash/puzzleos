#!/bin/bash
# Runs the Put mock-backend tests. No root, no btrfs. SPDX-License-Identifier: Apache-2.0
here=$(cd "$(dirname "$0")" && pwd)
exec python3 -B "$here/test-put.py" "$@"
