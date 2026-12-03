import importlib
from datetime import timedelta
from smtplib import SMTPServerDisconnected
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Product, Reservation


class ReservationTests(TestCase):

    def setUp(self):
        self.user = get_user_model().objects.create_superuser(
            "u", email="u@example.com", password="p")
        self.client.force_login(self.user)

    def make(self, **kwargs):
        return Reservation.objects.create(
            user=self.user, reserved_end_date=timezone.now() + timedelta(1),
            **kwargs)

    def test_migrations_are_complete(self):
        call_command("makemigrations", "djreservation", check=True,
                     dry_run=True, verbosity=0)

    def test_modules_import(self):
        for name in ("register", "contrib.CRUD", "product_manager"):
            importlib.import_module("djreservation." + name)

    def test_create_and_finish(self):
        response = self.client.post(reverse("add_user_reservation"), {
            "reserved_start_date": "2030-01-01 10:00",
            "reserved_end_date": "2030-01-02 10:00"})
        reservation = Reservation.objects.get()
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.assertEqual(self.client.cookies["reservation"].value,
                         str(reservation.pk))
        self.assertEqual(self.client.get(
            reverse("finish_reservation")).status_code, 200)
        self.assertEqual(self.client.post(
            reverse("finish_reservation")).status_code, 200)
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.REQUESTED)
        self.assertEqual(mail.outbox[0].to, ["u@example.com"])
        self.assertTrue(mail.outbox[0].alternatives)

    def test_mail_server_down_does_not_stop_the_reservation(self):
        reservation = self.make()
        reservation.status = Reservation.ACCEPTED
        for error in (ConnectionRefusedError(), SMTPServerDisconnected()):
            with mock.patch("djreservation.email.send_mail",
                            side_effect=error), \
                    self.assertLogs("djreservation.email", "ERROR"):
                reservation.save()
            reservation.refresh_from_db()
            self.assertEqual(reservation.status, Reservation.ACCEPTED)
            Reservation.objects.update(status=Reservation.REQUESTED)

    def test_list_delete_product_and_admin(self):
        reservation = self.make(status=Reservation.REQUESTED)
        product = Product.objects.create(
            reservation=reservation, amount=1, amount_field="pk",
            content_type=ContentType.objects.get_for_model(self.user),
            object_id=self.user.pk)
        for url in (reverse("reservation_list"),
                    reverse("admin:djreservation_reservation_changelist"),
                    reverse("admin:djreservation_reservation_change",
                            args=[reservation.pk])):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.get(reverse("delete_product_reservation",
                                args=[product.pk]))
        self.assertFalse(Product.objects.exists())
