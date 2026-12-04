#!/usr/bin/env python
"""Build the package and check it before publishing it.

    python scripts/check_dist.py DIST_DIR [--tag vX.Y.Z]

With --tag the version of the package has to be the one of the tag.
"""
import argparse
import email
import glob
import os
import shutil
import subprocess
import sys
import tarfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

IN_WHEEL = [
    "djreservation/models.py",
    "djreservation/migrations/0001_initial.py",
    "djreservation/templates/base.html",
    "djreservation/templates/djreservation/reservation_token.html",
    "djreservation/templates/djreservation/mail/email_base.html",
    "djreservation/locale/es/LC_MESSAGES/django.mo",
    "djreservation/static/js/bootstrap-datetimepicker.min.js",
]
IN_SDIST = ["tests/runtests.py", "docs/source/conf.py", "CHANGES.rst",
            "LICENSE", "pyproject.toml"]
NOT_IN_SDIST = ["demo/", ".github/", "scripts/"]


def fail(message):
    sys.exit("check_dist: " + message)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dist")
    parser.add_argument("--tag")
    args = parser.parse_args()

    shutil.rmtree(args.dist, ignore_errors=True)
    subprocess.check_call([sys.executable, "-m", "build", "--outdir",
                           args.dist, ROOT])
    wheels = glob.glob(os.path.join(args.dist, "*.whl"))
    sdists = glob.glob(os.path.join(args.dist, "*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        fail("expected one wheel and one sdist: %s" % (wheels + sdists))
    subprocess.check_call([sys.executable, "-m", "twine", "check",
                           "--strict"] + wheels + sdists)

    with zipfile.ZipFile(wheels[0]) as wheel:
        names = wheel.namelist()
        metadata = email.message_from_bytes(wheel.read(next(
            n for n in names if n.endswith(".dist-info/METADATA"))))
    for name in IN_WHEEL:
        if name not in names:
            fail("%s is not in the wheel" % name)
    for name in names:
        top = name.split("/")[0]
        if not (top == "djreservation" or top.endswith(".dist-info")):
            fail("%s should not be in the wheel" % name)
        if "/tests" in name or name.endswith((".pyc", ".pyo")):
            fail("%s should not be in the wheel" % name)
    if metadata["License-Expression"] != "GPL-3.0-or-later":
        fail("License-Expression: %s" % metadata["License-Expression"])

    with tarfile.open(sdists[0]) as sdist:
        names = [n.split("/", 1)[1] for n in sdist.getnames() if "/" in n]
    for name in IN_SDIST:
        if name not in names:
            fail("%s is not in the sdist" % name)
    for name in names:
        if name.startswith(tuple(NOT_IN_SDIST)):
            fail("%s should not be in the sdist" % name)

    version = metadata["Version"]
    if args.tag and args.tag != "v" + version:
        fail("the tag %s is not the version %s of pyproject.toml" % (
            args.tag, version))
    print("check_dist: %s %s is ok" % (metadata["Name"], version))


if __name__ == "__main__":
    main()
