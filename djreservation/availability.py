'''
How much of an object can be reserved.

The amount field of the object is what is in hand: the admin subtracts the
products when the reservation is borrowed and adds them back when it is
returned. Between the request and the loan the amount is held by:

- every product of a requested reservation,
- the approved products (borrowed=True) of an accepted reservation,

when the dates of that reservation overlap the dates asked for, and by what
the reservation being built already has.
'''

from django.contrib.contenttypes.models import ContentType
from django.db.models import Q, Sum

from .models import Product, Reservation


def lock(obj):
    """Reload obj blocking its row until the end of the transaction, so two
    reservations do not take the same amount at the same time."""
    return type(obj)._default_manager.select_for_update().get(pk=obj.pk)


def held_amount(obj, start, end, reservation=None):
    held = (Q(reservation__status=Reservation.REQUESTED) |
            Q(reservation__status=Reservation.ACCEPTED, borrowed=True))
    held &= Q(reservation__reserved_start_date__lt=end,
              reservation__reserved_end_date__gt=start)
    if reservation is not None:
        held = (held & ~Q(reservation=reservation)) | Q(
            reservation=reservation)
    return Product.objects.filter(
        held, content_type=ContentType.objects.get_for_model(obj),
        object_id=obj.pk).aggregate(total=Sum('amount'))['total'] or 0


def available_amount(obj, amount_field, start, end, reservation=None):
    return getattr(obj, amount_field) - held_amount(
        obj, start, end, reservation)


def lacking_products(reservation):
    """Products of the reservation that are not available anymore, with the
    rows of their objects blocked. Use it inside a transaction."""
    lacking = []
    seen = set()
    for product in reservation.product_set.select_related('content_type'):
        key = (product.content_type_id, product.object_id)
        if key in seen:
            continue
        seen.add(key)
        obj = product.content_object
        if obj is None or available_amount(
                lock(obj), product.amount_field,
                reservation.reserved_start_date,
                reservation.reserved_end_date, reservation) < 0:
            lacking.append(product)
    return lacking
