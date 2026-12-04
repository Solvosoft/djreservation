#!/usr/bin/env python
"""Run the tests: python tests/runtests.py [test labels]

They use the installed djreservation (tox installs the wheel), so the
templates, migrations and translations of the package are tested too. If it
is not installed, the one of this repository is used.
"""
import os
import sys
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main():
    # A deprecation of Django fails now and not in the release that removes
    # it.
    warnings.simplefilter("error", DeprecationWarning)
    warnings.simplefilter("error", PendingDeprecationWarning)

    # sys.path[0] is this folder; the root of the repository is not there.
    try:
        import djreservation
    except ImportError:
        sys.path.append(ROOT)
        import djreservation

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "settings")
    import django
    from django.conf import settings
    from django.test.utils import get_runner

    print("djreservation from %s, Django %s" % (
        os.path.dirname(djreservation.__file__), django.get_version()))
    django.setup()
    runner = get_runner(settings)()
    sys.exit(bool(runner.run_tests(sys.argv[1:] or [HERE])))


if __name__ == "__main__":
    main()
