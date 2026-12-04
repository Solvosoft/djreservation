#!/usr/bin/env python
"""Print the section of a version in CHANGES.rst: release_notes.py vX.Y.Z"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    version = sys.argv[1].removeprefix("v")
    with open(os.path.join(ROOT, "CHANGES.rst"), encoding="utf-8") as f:
        lines = f.read().splitlines()
    out = None
    for i, line in enumerate(lines):
        title = i + 1 < len(lines) and set(lines[i + 1]) == {"="} and line
        if title and out is not None:
            break
        if title == version:
            out = []
        elif out is not None and set(line) != {"="}:
            out.append(line)
    if out is None:
        sys.exit("release_notes: %s is not in CHANGES.rst" % version)
    print("\n".join(out).strip())


if __name__ == "__main__":
    main()
