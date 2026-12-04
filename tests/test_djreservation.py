import importlib
import os
import tempfile
import uuid
from datetime import timedelta
from smtplib import SMTPServerDisconnected
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core import mail
from django.core.management import call_command
from django.http import HttpResponse
from django.test import Client, TestCase, override_settings
from django.urls import include, path, reverse
from django.utils import timezone, translation
from django.utils.http import urlencode

from djreservation.forms import ProductForm
from djreservation.models import Product, Reservation, ReservationToken
from djreservation.product_manager import returned_reservation
from djreservation.register import ModelsRegistered
from djreservation.views import (ProductReservationView, SimpleProductReservation,
                    update_reservation_by_token)

# The reserved objects of these tests are content types: any model with a
# number is enough.

class ProductView(ProductReservationView):
    base_model = ContentType
    amount_field = "pk"
    extra_display_field = ["model"]


class SimpleView(SimpleProductReservation):
    base_model = ContentType
    amount_field = "pk"
    max_amount_field = "pk"


def get_urlpatterns():
    return [
        path("", lambda request: HttpResponse("home")),
        path("product/<int:modelpk>", ProductView.as_view(), name="product"),
        path("product", ProductView.as_view(), name="product_no_pk"),
        path("simple/<int:pk>", SimpleView.as_view(), name="simple"),
        # It is in djreservation.urls only with DJRESERVATION_TOKENIZE.
        path("token/<int:pk>/<str:token>/<int:status>",
             update_reservation_by_token, name="token"),
        path("", include("djreservation.urls")),
    ]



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
        self.assertEqual(len(mail.outbox), 1)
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

    def make_product(self, reservation):
        return Product.objects.create(
            reservation=reservation, amount=1, amount_field="pk",
            content_type=ContentType.objects.get_for_model(self.user),
            object_id=self.user.pk)

    def login_other(self):
        self.client.force_login(
            get_user_model().objects.create_user("other"))

    def test_delete_product(self):
        reservation = self.make()
        product = self.make_product(reservation)
        url = reverse("delete_product_reservation", args=[product.pk])
        self.client.cookies["reservation"] = str(reservation.pk)
        self.assertContains(
            self.client.get(reverse("finish_reservation")), url)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.logout()
        self.assertEqual(self.client.post(url).status_code, 302)
        self.login_other()
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.force_login(self.user)
        Reservation.objects.update(status=Reservation.ACCEPTED)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertTrue(Product.objects.exists())
        Reservation.objects.update(status=Reservation.BUILDING)
        self.client.cookies["reservation"] = str(reservation.pk)
        self.assertRedirects(self.client.post(url),
                             reverse("finish_reservation"))
        self.assertFalse(Product.objects.exists())

    def test_the_cookie_is_not_trusted(self):
        url = reverse("finish_reservation")
        mine = self.make()
        requested = self.make(status=Reservation.ACCEPTED)
        for value, status in ((mine.pk, 200), (requested.pk, 404), (0, 404),
                              ("x", 404), ("9" * 40, 404)):
            self.client.cookies["reservation"] = str(value)
            self.assertEqual(self.client.get(url).status_code, status, value)
        self.client.logout()
        self.client.cookies["reservation"] = str(mine.pk)
        self.assertEqual(self.client.post(url).status_code, 302)
        self.login_other()
        self.client.cookies["reservation"] = str(mine.pk)
        self.assertEqual(self.client.post(url).status_code, 404)
        mine.refresh_from_db()
        self.assertEqual(mine.status, Reservation.BUILDING)

    def test_anonymous_goes_to_login(self):
        self.client.logout()
        for name in ("add_user_reservation", "reservation_list",
                     "finish_reservation"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

    def test_next_stays_in_the_site(self):
        for next_url, expected in (("/there", "/there"),
                                   ("https://evil.example/", "/"),
                                   ("//evil.example/", "/"),
                                   ("javascript:alert(1)", "/")):
            response = self.client.post(
                reverse("add_user_reservation") + "?next=" + next_url, {
                    "reserved_start_date": "2030-01-01 10:00",
                    "reserved_end_date": "2030-01-02 10:00"})
            self.assertEqual(response.headers["Location"], expected)
            self.assertTrue(response.cookies["reservation"]["httponly"])
            del self.client.cookies["reservation"]

    def test_list_and_admin(self):
        reservation = self.make(status=Reservation.REQUESTED)
        self.make_product(reservation)
        for url in (reverse("reservation_list"),
                    reverse("admin:djreservation_reservation_changelist"),
                    reverse("admin:djreservation_reservation_change",
                            args=[reservation.pk])):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_returned_products_give_back_the_amount(self):
        reservation = self.make(status=Reservation.RETURNED)
        product = self.make_product(reservation)
        Product.objects.update(borrowed=True, amount_field="object_id")
        target = self.make_product(reservation)
        Product.objects.filter(pk=product.pk).update(
            content_type=ContentType.objects.get_for_model(Product),
            object_id=target.pk)
        before = target.object_id
        returned_reservation(reservation, [str(product.pk)], False)
        target.refresh_from_db()
        self.assertEqual(target.object_id, before + 1)

    def test_create_with_explicit_pk(self):
        self.assertEqual(self.make(pk=1234).pk, 1234)
        self.assertEqual(mail.outbox, [])

    def test_loaddata(self):
        reservation = self.make(status=Reservation.ACCEPTED)
        with tempfile.TemporaryDirectory() as folder:
            fixture = os.path.join(folder, "reservations.json")
            call_command("dumpdata", "djreservation.reservation",
                         output=fixture, verbosity=0)
            # In a database without the reservation and over another status:
            # restoring data does not send emails.
            Reservation.objects.all().delete()
            call_command("loaddata", fixture, verbosity=0)
            Reservation.objects.update(status=Reservation.REQUESTED)
            call_command("loaddata", fixture, verbosity=0)
        self.assertEqual(Reservation.objects.get().pk, reservation.pk)
        self.assertEqual(Reservation.objects.get().status,
                         Reservation.ACCEPTED)
        self.assertEqual(mail.outbox, [])

    def test_admin_search(self):
        self.user.first_name = "Ana"
        self.user.save()
        self.make(status=Reservation.REQUESTED)
        url = reverse("admin:djreservation_reservation_changelist")
        for text, count in (("ana", 1), ("nobody", 0)):
            response = self.client.get(url, {"q": text})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context["cl"].result_count, count)

    def test_product_form_with_wrong_amounts(self):
        for amount in ("", "x", "0", "-1", "6", "nan", "inf"):
            form = ProductForm({"amount": amount, "model_instance": "1",
                                "available_amount": "999"},
                               initial={"available_amount": 5})
            self.assertFalse(form.is_valid(), amount)
        self.assertFalse(ProductForm({"amount": "1", "model_instance": "1",
                                      "available_amount": "999"}).is_valid())
        self.assertTrue(ProductForm({"amount": "5", "model_instance": "1"},
                                    initial={"available_amount": 5}
                                    ).is_valid())


@override_settings(ROOT_URLCONF=tuple(get_urlpatterns()))
class ProductViewsTests(TestCase):

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            "u", email="u@example.com", password="p")
        self.client.force_login(self.user)
        # The pk is the stock of the item (amount_field = "pk").
        self.item = ContentType.objects.order_by("pk")[4]
        self.stock = self.item.pk
        self.url = reverse("product", args=[self.item.pk])
        self.data = {"amount": 1, "available_amount": self.item.pk,
                     "model_instance": self.item.pk}

    def start_reservation(self):
        reservation = Reservation.objects.create(
            user=self.user, reserved_end_date=timezone.now() + timedelta(1))
        self.client.cookies["reservation"] = str(reservation.pk)
        return reservation

    def test_product_needs_login(self):
        self.client.logout()
        for response in (self.client.get(self.url),
                         self.client.post(self.url, self.data)):
            self.assertEqual(response.status_code, 302)
            self.assertIn("/login/", response.headers["Location"])
        self.assertFalse(Product.objects.exists())

    def test_product_needs_a_started_reservation(self):
        for response in (self.client.get(self.url),
                         self.client.post(self.url, self.data)):
            self.assertRedirects(
                response, reverse("add_user_reservation") + "?" +
                urlencode({"next": self.url}), fetch_redirect_response=False)
        self.assertFalse(Product.objects.exists())

    def test_product_is_added(self):
        reservation = self.start_reservation()
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(
            self.client.post(self.url, self.data).status_code, 302)
        self.assertEqual(
            self.client.post(reverse("product_no_pk"),
                             self.data).status_code, 302)
        self.assertEqual(
            [p.content_object for p in reservation.product_set.all()],
            [self.item] * 2)

    def test_missing_object_is_404(self):
        self.start_reservation()
        missing = reverse("product", args=[999999])
        self.assertEqual(self.client.get(missing).status_code, 404)
        self.assertEqual(
            self.client.post(missing, self.data).status_code, 404)
        no_pk = reverse("product_no_pk")
        self.assertEqual(self.client.get(no_pk).status_code, 404)
        for value in ("999999", "x", ""):
            self.assertEqual(self.client.post(
                no_pk, dict(self.data, model_instance=value)).status_code, 404)

    def test_registered_models(self):
        registry = ModelsRegistered()
        registry.register(ContentType, "pk", ["model"])
        registry.register(Product, "amount")
        self.assertEqual(ModelsRegistered().get_urls(), [])
        urls = registry.get_urls()
        self.assertEqual(
            [u.name for u in urls],
            ["reserve_product_contenttypes_ContentType",
             "reserve_product_djreservation_Product"])
        self.start_reservation()
        with override_settings(ROOT_URLCONF=tuple(get_urlpatterns() + urls)):
            url = reverse(urls[0].name, args=[self.item.pk])
            self.assertEqual(self.client.get(url).status_code, 200)
            self.assertEqual(
                self.client.post(url, self.data).status_code, 302)
        self.assertEqual(Product.objects.get().content_object, self.item)

    def test_simple_reservation(self):
        url = reverse("simple", args=[self.item.pk])
        data = dict(self.data, reserved_start_date="2030-01-01 10:00",
                    reserved_end_date="2030-01-02 10:00")
        self.client.logout()
        for response in (self.client.get(url), self.client.post(url, data)):
            self.assertEqual(response.status_code, 302)
            self.assertIn("/login/", response.headers["Location"])
        self.assertFalse(Reservation.objects.exists())
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(Reservation.objects.get().status,
                         Reservation.REQUESTED)
        self.assertEqual(len(mail.outbox), 1)

    def test_the_available_amount_is_not_of_the_client(self):
        self.start_reservation()
        data = dict(self.data, amount=self.item.pk + 1, available_amount=9999,
                    reserved_start_date="2030-01-01 10:00",
                    reserved_end_date="2030-01-02 10:00")
        for url in (self.url, reverse("product_no_pk"),
                    reverse("simple", args=[self.item.pk])):
            response = self.client.post(url, data)
            self.assertContains(
                response, "You requested more than product available")
        self.assertFalse(Product.objects.exists())
        self.assertEqual(Reservation.objects.count(), 1)

    def test_simple_reservation_without_amount(self):
        response = self.client.post(
            reverse("simple", args=[self.item.pk]),
            {"reserved_start_date": "2030-01-01 10:00",
             "reserved_end_date": "2030-01-02 10:00"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Reservation.objects.exists())

    def test_token(self):
        self.client.logout()
        for status in (Reservation.ACCEPTED, Reservation.DENIED):
            mail.outbox.clear()
            reservation = self.start_reservation()
            Reservation.objects.filter(pk=reservation.pk).update(
                status=Reservation.REQUESTED)
            product = Product.objects.create(
                reservation=reservation, amount=1, amount_field="pk",
                content_object=self.item)
            token = ReservationToken.objects.create(reservation=reservation)
            url = reverse("token", args=[reservation.pk, token.token, status])

            # Opening the link, like a scanner of emails does, changes nothing
            response = self.client.get(url)
            self.assertContains(
                response, dict(Reservation.STATUS)[status])
            self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertEqual(self.client.head(url).status_code, 200)
            self.assertEqual(self.client.put(url).status_code, 405)
            self.assertEqual(Client(enforce_csrf_checks=True).post(
                url).status_code, 403)
            for args in ((reservation.pk, uuid.uuid4(), status),
                         (reservation.pk, "abc", status),
                         (reservation.pk, token.token, 9)):
                wrong = reverse("token", args=args)
                self.assertEqual(self.client.get(wrong).status_code, 404)
                self.assertEqual(self.client.post(wrong).status_code, 404)
            reservation.refresh_from_db()
            self.assertEqual(reservation.status, Reservation.REQUESTED)
            self.assertEqual(mail.outbox, [])

            self.assertEqual(self.client.post(url).status_code, 302)
            reservation.refresh_from_db()
            product.refresh_from_db()
            self.assertEqual(reservation.status, status)
            self.assertEqual(product.borrowed, status == Reservation.ACCEPTED)
            self.assertEqual(len(mail.outbox), 1)
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_spanish(self):
        with translation.override("es"):
            for text in ("You have to start a reservation first",
                         "Update the reservation", "New status", "Confirm",
                         "No reservations saved yet"):
                self.assertNotEqual(translation.gettext(text), text)

    def other_reservation(self, amount, status=Reservation.REQUESTED,
                          borrowed=False, days=0):
        start = timezone.now() + timedelta(days)
        reservation = Reservation.objects.create(
            user=get_user_model().objects.create_user(str(uuid.uuid4())),
            reserved_start_date=start,
            reserved_end_date=start + timedelta(1))
        Reservation.objects.filter(pk=reservation.pk).update(status=status)
        Product.objects.create(reservation=reservation, amount=amount,
                               amount_field="pk", content_object=self.item,
                               borrowed=borrowed)

    def add(self, amount):
        return self.client.post(self.url, dict(self.data, amount=amount))

    def test_the_cart_does_not_exceed_the_stock(self):
        reservation = self.start_reservation()
        self.assertEqual(self.add(self.stock - 1).status_code, 302)
        self.assertContains(self.add(2),
                            "You requested more than product available")
        self.assertEqual(self.add(1).status_code, 302)
        self.assertEqual(self.client.get(self.url).context["available_amount"],
                         0)
        self.assertEqual(reservation.product_set.count(), 2)

    def test_other_reservations_hold_the_stock(self):
        self.start_reservation()
        self.other_reservation(1)
        self.other_reservation(1, Reservation.ACCEPTED, borrowed=True)
        # They do not hold: other dates, denied, returned, being built, and
        # products not approved of an accepted reservation.
        self.other_reservation(self.stock, days=5)
        for status in (Reservation.DENIED, Reservation.RETURNED,
                       Reservation.BUILDING):
            self.other_reservation(self.stock, status, borrowed=True)
        self.other_reservation(self.stock, Reservation.ACCEPTED)
        self.assertEqual(self.client.get(self.url).context["available_amount"],
                         self.stock - 2)
        self.assertContains(self.add(self.stock - 1),
                            "You requested more than product available")
        self.assertEqual(self.add(self.stock - 2).status_code, 302)

    def test_finish_checks_the_stock_again(self):
        reservation = self.start_reservation()
        self.assertEqual(self.add(self.stock).status_code, 302)
        # Other user finished first.
        self.other_reservation(1)
        response = self.client.post(reverse("finish_reservation"))
        self.assertRedirects(response, reverse("finish_reservation"),
                             fetch_redirect_response=False)
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.BUILDING)
        self.assertEqual(mail.outbox, [])
        self.assertIn(str(self.item), str(list(
            response.wsgi_request._messages)))
        Product.objects.exclude(reservation=reservation).delete()
        self.assertEqual(
            self.client.post(reverse("finish_reservation")).status_code, 200)
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.REQUESTED)

    def test_simple_reservation_checks_the_dates(self):
        url = reverse("simple", args=[self.item.pk])
        self.other_reservation(self.stock - 1, days=10)
        start = timezone.localtime() + timedelta(10)
        data = dict(self.data, amount=2,
                    reserved_start_date=start.strftime("%Y-%m-%d %H:%M"),
                    reserved_end_date=(start + timedelta(hours=2)).strftime(
                        "%Y-%m-%d %H:%M"))
        self.assertContains(self.client.post(url, data),
                            "You requested more than product available")
        self.assertEqual(Reservation.objects.filter(user=self.user).count(), 0)
        later = start + timedelta(5)
        data.update(reserved_start_date=later.strftime("%Y-%m-%d %H:%M"),
                    reserved_end_date=(later + timedelta(hours=2)).strftime(
                        "%Y-%m-%d %H:%M"))
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.assertEqual(Reservation.objects.filter(user=self.user).count(), 1)
