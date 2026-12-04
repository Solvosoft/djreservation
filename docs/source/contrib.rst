Contrib CRUD
##############

Create a CRUD (Create, Remove, Update, Detail)  using one class.
It Work if user is loggin.

ObjectView
'''''''''''''

Create simple models, than not need set request.user

Example:

.. code:: python 

    from djreservation.contrib.CRUD import ObjectView
    class TShirt(ObjectView):
        model = TShirtmodel  # requiered
        template_name_base = "tshirt/tshirt"  # not required but recomendable
        namespace = "tshirt"  # required
        fields = [ ... ]  # not required

    tshirts = TShirt()

set urlpatterns in urls.py, the name has to be the `namespace` of the class

.. code:: python 

    from django.urls import include, path

    urlpatterns = [
        ...
        path('tshirts/', include((tshirts.get_urls(), "tshirt"))),
    ]

UserObjectView
'''''''''''''''''

If your models have a user field and want to set automátically the user them

from djreservation.contrib.CRUD import UserObjectView

.. code:: python 

    from djreservation.contrib.CRUD import UserObjectView
    class SpeakpropposeCRUD(UserObjectView):
        model = Speakproppose  # requiered
        template_name_base = "tshirt/tshirt"  # not required but recomendable
        namespace = "proppose"  # required
        fields = [ fields with out user ]  # not required

    propposes = SpeakpropposeCRUD()

set urlpatterns in urls.py, the name has to be the `namespace` of the class

.. code:: python 

    from django.urls import include, path

    urlpatterns = [
        ...
        path('propposes/', include((propposes.get_urls(), "proppose"))),
    ]

