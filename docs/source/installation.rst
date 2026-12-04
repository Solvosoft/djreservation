Installation
###############


Install with pip 

.. code:: bash

	$ pip install django-reservation

In settings.py 
''''''''''''''''''

Set "djreservation" in your INSTALLED_APPS.

.. code:: python

	INSTALLED_APPS = [
			...
		'djreservation'
	]

Set 'djreservation.middleware.ReservationMiddleware' in MIDDLEWARE

.. code:: python

	MIDDLEWARE = [
			...
		'djreservation.middleware.ReservationMiddleware'
	]

.. note:: Middleware is not necesary if you just use `SimpleProductReservation`


Configure your email settings. Since Django 6.1 use MAILERS:

.. code:: python

	DEFAULT_FROM_EMAIL = "mail@example.com"
	MAILERS = {
		"default": {
			"BACKEND": "django.core.mail.backends.smtp.EmailBackend",
			"OPTIONS": {"host": "localhost", "port": 1025},
		},
	}

With Django 5.2 and 6.0 use ``EMAIL_HOST`` and ``EMAIL_PORT`` instead.



Configure database
''''''''''''''''''''''

Run migrations 

.. code:: bash

	python manage.py migrate

In urls.py
'''''''''''

Append django reservation to  urlpatterns 

.. code:: python 

	from djreservation import urls as djreservation_urls

	urlpatterns = [
		...
		
	] + djreservation_urls.urlpatterns

