# encoding: utf-8

'''
Free as freedom will be 2/9/2016

@author: luisza
'''

from __future__ import unicode_literals
from djreservation.views import ProductReservationView
from django.urls import re_path


class ModelsRegistered(object):

    def __init__(self):
        self.views = []

    def register(self,
                 base_model,
                 amount_field,
                 extra_display_field=(),
                 view=ProductReservationView
                 ):

        self.views.append((base_model, view.as_view(
            base_model=base_model,
            amount_field=amount_field,
            extra_display_field=extra_display_field)))

    def get_urls(self):
        dev = []

        for base_model, view in self.views:
            appname = base_model._meta.app_label
            modelname = base_model.__name__
            dev.append(
                re_path(r"^regProduct/%s/%s/(?P<modelpk>\d+)$" % (
                    appname, modelname),
                    view,
                    name="reserve_product_%s_%s" % (
                    appname, modelname))

            )
        return dev


register_product = ModelsRegistered()
