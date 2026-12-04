Changes
#######

0.3.0
=====

Supports Django 5.2, 6.0 and 6.1 on Python 3.10 to 3.14 (Django 6 needs Python 3.12).

Check when upgrading
--------------------

- Migration 0008 changes the ids to ``BigAutoField``: it rewrites the tables, make a backup and plan a window for big tables.
- The reservation and product views need a logged user (set ``LOGIN_URL``). ``ProductReservationView`` also needs a started reservation and redirects to create one.
- Deleting a product needs POST: templates that override ``reservation_confirm.html`` have to use a form.
- The token links of the emails show a confirmation page; only POST changes the status.
- ``ProductForm`` takes ``available_amount`` from ``initial`` and not from the browser. ``SimpleProductReservation`` needs ``max_amount_field``.
- The available amount subtracts what other reservations hold for the same dates (see "Available amount" in the documentation).
- Finishing a reservation sends one email instead of two; ``loaddata`` sends none.

- Django 6.1 asks for ``MAILERS`` to send email; the installation docs show it.

Packaging
---------

- ``pyproject.toml`` (hatchling) instead of ``setup.py``; the license is ``GPL-3.0-or-later``.
- The tests are not in the package anymore.
- Published from GitHub Actions with Trusted Publishing when a tag is pushed.

Fixed
-----

- Overbooking: the same product many times in a reservation, or in reservations of the same dates.
- A user could delete products of other users' reservations. Thanks to Peter Wilfahrt (https://github.com/p-w) for reporting it.
- The reservation cookie was not checked against the user; open redirect in ``next``.
- ``register_product``, returned products of the admin, the admin search, the token links and wrong amounts in ``ProductForm`` raised errors.
- ``loaddata`` and creating a reservation with an explicit pk raised errors.
