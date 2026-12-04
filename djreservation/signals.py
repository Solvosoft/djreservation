
'''
Free as freedom will be 5/10/2016

@author: luisza
'''

from django.db.models.signals import pre_save
from django.dispatch import receiver

from djreservation.email import send_reservation_email
from djreservation.models import Reservation


@receiver(pre_save, sender=Reservation)
def update_product_related(sender, **kwargs):
    instance = kwargs['instance']
    # raw: loaddata is restoring data, nobody changed the status.
    if kwargs.get('raw') or instance.pk is None:
        return
    status = sender.objects.filter(
        pk=instance.pk).values_list('status', flat=True).first()
    # None: a new reservation with an explicit pk.
    if status is None or instance.status == status:
        return

    send_reservation_email(instance, instance.user)
