# encoding: utf-8

'''
Free as freedom will be 2/9/2016

@author: luisza
'''

from __future__ import unicode_literals
from djreservation.models import Reservation


class ReservationMiddleware(object):

    def __init__(self, get_response):
        self.get_response = get_response
        # One-time configuration and initialization.

    def __call__(self, request):
        # Code to be executed for each request before
        # the view (and later middleware) are called.
        pk = request.COOKIES.get('reservation', '')
        # The cookie is only a hint: the reservation has to be of the user
        # and not be requested yet.
        if pk.isascii() and pk.isdigit():
            user = getattr(request, 'user', None)
            if user is not None and user.is_authenticated:
                reservation = Reservation.objects.filter(
                    pk=pk, user=user, status=Reservation.BUILDING).first()
                if reservation is not None:
                    request.reservation = reservation

        response = self.get_response(request)

        return response
