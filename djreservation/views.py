from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import render, get_object_or_404,\
    redirect
from django.views.generic.edit import CreateView
from .availability import available_amount, lacking_products, lock
from .models import Product, Reservation, ReservationToken
from .forms import ProductForm, ReservationForm
from django.http.response import HttpResponseRedirect, Http404
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from django.utils.translation import gettext_lazy as _
from .email import send_reservation_email
from django.views.generic.list import ListView

from django.contrib import messages
from .settings import (END_RESERVATION_DATETIME,
                       START_RESERVATION_DATETIME,
                       TOKENIZE)


def get_base_url(request):
    protocol = request.is_secure() and 'https://' or 'http://'
    return protocol + request.get_host()


def set_reservation_cookie(request, response, value):
    response.set_cookie("reservation", value, httponly=True, samesite="Lax",
                        secure=request.is_secure())


class ReservationList(LoginRequiredMixin, ListView):
    model = Reservation
    paginate_by = 10

    def get_queryset(self):
        queryset = ListView.get_queryset(self)
        queryset = queryset.filter(user=self.request.user).exclude(
            status=Reservation.BUILDING).order_by('-updated_datetime', 'status')
        return queryset


class CreateReservation(LoginRequiredMixin, CreateView):
    model = Reservation
    form_class = ReservationForm
    success_url = "/"

    def get_success_url(self):
        next_url = self.request.GET.get('next')
        if next_url and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={self.request.get_host()},
                require_https=self.request.is_secure()):
            return next_url
        return super(CreateReservation, self).get_success_url()

    def get_success_view(self):
        response = HttpResponseRedirect(self.get_success_url())
        set_reservation_cookie(self.request, response, str(self.object.pk))
        return response

    def get_form_class(self):
        form = CreateView.get_form_class(self)

        form.request = self.request
        return form

    def form_valid(self, form):
        self.object = form.save(commit=False)
        self.object.user = self.request.user
        self.object.save()
        if TOKENIZE:
            ReservationToken.objects.create(
                reservation=self.object,
                base_url=get_base_url(self.request))
        send_reservation_email(self.object, self.request.user)

        messages.success(self.request, _('Reservation created'))

        return self.get_success_view()


@login_required
def finish_reservation(request):
    if not hasattr(request, 'reservation'):
        raise Http404(_("No reservation object started"))

    if request.method == "GET":
        response = render(
            request,
            'djreservation/reservation_confirm.html',
            {"reservation": request.reservation})
    elif request.method == "POST":
        reservation = request.reservation
        with transaction.atomic():
            lacking = lacking_products(reservation)
            if not lacking:
                reservation.status = reservation.REQUESTED
                # The change of status sends the email
                # (djreservation.signals).
                reservation.save()
        if lacking:
            for product in lacking:
                messages.error(request, _(
                    'There is not enough %(object)s for the dates of the '
                    'reservation') % {'object': product.content_object or
                                      _('a deleted object')})
            return redirect(reverse("finish_reservation"))
        request.reservation = None
        response = render(
            request, 'djreservation/reservation_finished.html')
        set_reservation_cookie(request, response, "0")
        messages.success(request, _('Reservation finised'))
    return response


class SimpleProductReservation(LoginRequiredMixin, CreateView):
    model = Reservation
    form_class = ReservationForm
    success_url = "/"
    base_model = None
    amount_field = None
    max_amount_field = None
    extra_display_field = None
    template_name = 'djreservation/simple_reservation.html'
    product_form_class = ProductForm
    product_form = None

    def get_product_form(self, instance, post_context=False):
        self.product_form.initial['model_instance'] = self.pk

        if not post_context:
            self.product_form.initial['amount'] = 1
        if self.max_amount_field and hasattr(instance, self.max_amount_field):
            self.product_form.initial['available_amount'] = getattr(
                instance, self.max_amount_field)
        return self.product_form

    def get_context_data(self, **kwargs):
        context = CreateView.get_context_data(self, **kwargs)
        instance = get_object_or_404(self.base_model, pk=self.pk)
        context['object'] = instance

        context['product_form'] = self.get_product_form(instance)
        return context

    def get_form_kwargs(self):
        kwargs = CreateView.get_form_kwargs(self)
        if END_RESERVATION_DATETIME:
            kwargs['initial']['reserved_end_date'] = END_RESERVATION_DATETIME
        if START_RESERVATION_DATETIME:
            kwargs['initial'][
                'reserved_start_date'] = START_RESERVATION_DATETIME
        return kwargs

    @transaction.atomic
    def form_valid(self, form):
        if not self.product_form.is_valid():
            return self.form_invalid(form)

        reservation = form.save(commit=False)
        if self.max_amount_field:
            amount = self.product_form.cleaned_data['amount']
            if amount > available_amount(
                    lock(self.base_instance), self.max_amount_field,
                    reservation.reserved_start_date,
                    reservation.reserved_end_date):
                self.product_form.add_error(None, _(
                    "You requested more than product available"))
                return self.form_invalid(form)
        reservation.user = self.request.user
        reservation.status = Reservation.REQUESTED
        reservation.save()
        self.object = Product(
            amount=self.product_form.cleaned_data['amount'],
            amount_field=self.amount_field,
            reservation=reservation,
            content_object=self.base_instance
        )
        self.object.save()

        if TOKENIZE:
            ReservationToken.objects.create(
                reservation=reservation,
                base_url=get_base_url(self.request)
            )

        send_reservation_email(reservation, self.request.user)
        messages.success(self.request, _('Reservation created successful'))
        return self.get_success_view()

    def get(self, request, *args, **kwargs):

        self.pk = kwargs.pop('pk')
        self.product_form = self.product_form_class()
        return super(SimpleProductReservation, self).get(
            request, *args, **kwargs
        )

    def post(self, request, *args, **kwargs):
        self.pk = kwargs.pop('pk')
        self.product_form = self.product_form_class(request.POST)
        self.base_instance = get_object_or_404(self.base_model, pk=self.pk)
        self.get_product_form(self.base_instance, post_context=True)
        self.product_form.is_valid()
        return CreateView.post(self, request, *args, **kwargs)

    def get_success_view(self):
        return HttpResponseRedirect(self.get_success_url())


class ProductReservationView(LoginRequiredMixin, CreateView):
    model = Product
    base_model = None
    amount_field = None
    extra_display_field = ()
    form_class = ProductForm
    success_url = "/"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and getattr(
                request, 'reservation', None) is None:
            messages.info(request, _('You have to start a reservation first'))
            return redirect("%s?%s" % (
                reverse("add_user_reservation"),
                urlencode({'next': request.get_full_path()})))
        return super().dispatch(request, *args, **kwargs)

    def get_instance(self, pk):
        try:
            return get_object_or_404(self.base_model, pk=pk)
        except (ValueError, ValidationError):
            # The pk comes from the request and is not of the type of the key.
            raise Http404()

    def get_success_view(self):
        return HttpResponseRedirect(self.get_success_url())

    def get_available_amount(self, instance=None):
        reservation = self.request.reservation
        return available_amount(
            instance or self.instance, self.amount_field,
            reservation.reserved_start_date, reservation.reserved_end_date,
            reservation)

    def get_extra_fields(self):
        extra_fields = []
        for field in self.extra_display_field:
            if hasattr(self.instance, "get_%s_display" % field):
                value = getattr(self.instance, "get_%s_display" % field)()
            else:
                value = getattr(self.instance, field)
            extra_fields.append({
                'label': self.instance._meta.get_field(
                    field).verbose_name,
                'value': value
            })
        return extra_fields

    def get_context_data(self, **kwargs):
        context = CreateView.get_context_data(self, **kwargs)

        context['extra_fields'] = self.get_extra_fields()
        context["instance"] = self.instance
        context["available_amount"] = self.get_available_amount()
        return context

    @transaction.atomic
    def form_valid(self, form):
        # Again, with the row blocked: other reservation could have taken it
        # after the form was validated.
        if form.cleaned_data['amount'] > self.get_available_amount(
                lock(self.instance)):
            form.add_error(None, _(
                "You requested more than product available"))
            return self.form_invalid(form)
        self.object = Product(
            amount=form.cleaned_data['amount'],
            amount_field=self.amount_field,
            reservation=self.request.reservation,
            content_object=self.instance,

        )
        self.object.save()
        messages.success(self.request, _('Product added successful'))
        return self.get_success_view()

    def get_form_kwargs(self):
        kwargs = CreateView.get_form_kwargs(self)
        kwargs['initial']['model_instance'] = str(self.instance.pk)
        kwargs['initial']["available_amount"] = self.get_available_amount()
        return kwargs

    def get(self, request, *args, **kwargs):
        self.instance = self.get_instance(kwargs.pop("modelpk", None))
        return CreateView.get(self, request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        self.instance = self.get_instance(
            kwargs.pop("modelpk", None) or request.POST.get("model_instance"))
        return CreateView.post(self, request, *args, **kwargs)


@login_required
@require_POST
def deleteProduct(request, pk):
    product = get_object_or_404(
        Product, pk=pk, reservation__user=request.user,
        reservation__status=Reservation.BUILDING)
    product.delete()
    messages.success(request, _('Product deleted successful'))
    return redirect(reverse("finish_reservation"))


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def update_reservation_by_token(request, pk, token, status):
    try:
        token_reservation = get_object_or_404(
            ReservationToken, reservation=pk, token=token)
    except ValidationError:
        # The url also accepts texts that are not an uuid.
        raise Http404()
    status = int(status)
    status_available = list(dict(Reservation.STATUS).keys())
    if status not in status_available:
        raise Http404()

    reservation = token_reservation.reservation

    if request.method != "POST":
        # Programs also open the links of an email (antivirus, previews), so
        # the status only changes when a person confirms it.
        return render(request, 'djreservation/reservation_token.html', {
            'reservation': reservation,
            'new_status': dict(Reservation.STATUS)[status]})

    if status == Reservation.ACCEPTED:
        reservation.product_set.all().update(borrowed=True)
    reservation.status = status
    reservation.save()
    token_reservation.delete()
    messages.success(request, _('Reservation updated successful'))
    return redirect("/")
