Contributing
############

Development
===========

.. code:: bash

    pip install -e . tox pre-commit
    pre-commit install
    python tests/runtests.py      # the tests with the Django you have
    tox                           # every supported Django and Python
    tox run -e package            # build the package and check it

The tests are in ``tests/`` with their own settings (the demo is only an
example). A deprecation warning of Django is an error: it fails years before
the release that removes the deprecated feature.

Supported versions
==================

djreservation supports the Django versions that have security support from
Django (https://www.djangoproject.com/download/#supported-versions) and the
Python versions that each of them supports.

When a new Django is released:

1. Add its environment to ``tox.ini`` and to ``.github/workflows/tests.yml``.
2. Add its classifier in ``pyproject.toml``.
3. Release a new version.

When a Django loses its support:

1. Remove its environment and classifier, and raise ``Django>=`` in
   ``pyproject.toml`` (and ``requires-python`` if it changes).
2. Raise ``--target-version`` of django-upgrade in
   ``.pre-commit-config.yaml`` and run ``pre-commit run --all-files``.

Every week the CI also tests the next pre-release and the development
branch of Django (``djpre`` and ``djmain``); they do not block a pull
request, a failure there is the work for the next Django.

Releasing
=========

1. Write the changes in ``CHANGES.rst`` and the version in
   ``pyproject.toml``; merge them to master.
2. Tag and push: ``git tag v0.3.0 && git push origin v0.3.0``.

The ``release`` workflow runs the tests, builds and checks the package (the
version has to be the one of the tag), publishes it in PyPI and creates the
GitHub release with the notes of ``CHANGES.rst``.

It publishes with Trusted Publishing, without tokens. Once, an owner of the
project in PyPI adds the publisher (Manage → Publishing): owner
``Solvosoft``, repository ``djreservation``, workflow ``release.yml``,
environment ``pypi``. In GitHub, the environment ``pypi`` (Settings →
Environments) can require an approval before publishing.
