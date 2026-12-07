import os
import re
import pymupdf as fitz
import random
import mimetypes
import uuid
import requests
from smtplib import SMTPException
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core import serializers
from django.core.paginator import Paginator
from django.core.mail import EmailMessage
from django.db import transaction
from django.db.models import CharField, F, Q, Count
from django.db.models.functions import Cast
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone

from .models import ActionResearchModel, LessonPlanModel, PurchaseModel
from django.views.decorators.http import require_POST
from .forms import (
    ActionResearchEditForm,
    ActionResearchUploadForm,
    CompleteProfileForm,
    LessonPlanEditForm,
    LessonPlanUploadForm,
)


@login_required
@require_POST
def complete_profile(request):

    form = CompleteProfileForm(request.POST)

    if form.is_valid():

        request.user.first_name = form.cleaned_data["first_name"]
        request.user.last_name = form.cleaned_data["last_name"]

        request.user.save(update_fields=["first_name", "last_name"])

        messages.success(request, "Your profile details have been saved.")

        if not request.user.email:
            return redirect("account_email")

        return redirect("home")

    messages.error(request, "Please enter your first name and last name.")
    return redirect("home")

@login_required
def my_store(request):

    purchases = PurchaseModel.objects.filter(
        user=request.user,
        status='PAID'
    ).select_related(
        'action_research',
        'lesson_plan'
    ).order_by('-paid_at')

    return render(
        request,
        'pages/my_store.html',
        {
            'purchases': purchases
        }
    )


def _dashboard_file_page(request, queryset, filter_definitions, ordering):
    search_query = request.GET.get("q", "").strip()
    if search_query:
        queryset = search_model_fields(queryset.model, search_query)

    selected_filters = {}
    for parameter, (field_name, allowed_values) in filter_definitions.items():
        value = request.GET.get(parameter, "").strip()
        if value in allowed_values:
            queryset = queryset.filter(**{field_name: allowed_values[value]})
            selected_filters[parameter] = value

    page_obj = Paginator(queryset.order_by(ordering), 20).get_page(
        request.GET.get("page")
    )
    query_parameters = request.GET.copy()
    query_parameters.pop("page", None)
    return {
        "page_obj": page_obj,
        "search_query": search_query,
        "selected_filters": selected_filters,
        "pagination_query": query_parameters.urlencode(),
    }


@staff_member_required
def dashboard(request):
    page_context = _dashboard_file_page(
        request,
        ActionResearchModel.objects.all(),
        {
            "subject": (
                "subject",
                dict(ActionResearchModel._meta.get_field("subject").choices),
            ),
            "status": ("is_approved", {"approved": True, "pending": False}),
        },
        "-date_uploaded",
    )

    context = {
        "dashboard_type": "research",
        "dashboard_page": "files",
        "subject_options": ActionResearchModel._meta.get_field(
            "subject"
        ).choices,
        "status_options": (("approved", "Approved"), ("pending", "Pending")),
        "active_page": "action_research_dashboard",
        **page_context,
    }

    return render(request, 'dashboard/research_lesson_dashboard.html', context)


@staff_member_required
def action_research_dashboard_overview(request):
    total_research = ActionResearchModel.objects.count()
    approved_research = ActionResearchModel.objects.filter(
        is_approved=True
    ).count()
    pending_research = ActionResearchModel.objects.filter(
        is_approved=False
    ).count()
    subject_statistics = (
        ActionResearchModel.objects
        .values('subject')
        .annotate(total=Count('id'))
        .order_by('-total')
    )
    context = {
        "dashboard_type": "research",
        "dashboard_page": "overview",
        "total_research": total_research,
        "approved_research": approved_research,
        "pending_research": pending_research,
        "subject_statistics": subject_statistics,
        "active_page": "action_research_dashboard_overview",
    }
    return render(request, "dashboard/research_lesson_dashboard.html", context)


@staff_member_required
def lesson_plan_dashboard(request):
    page_context = _dashboard_file_page(
        request,
        LessonPlanModel.objects.all(),
        {
            "subject": (
                "subject",
                dict(LessonPlanModel._meta.get_field("subject").choices),
            ),
            "class_level": (
                "class_level",
                dict(LessonPlanModel.CLASS_LEVEL_CHOICES),
            ),
            "term": ("term", dict(LessonPlanModel.TERM_CHOICES)),
            "status": ("is_approved", {"approved": True, "pending": False}),
        },
        "-created_at",
    )
    context = {
        "dashboard_type": "lesson_plans",
        "dashboard_page": "files",
        "subject_options": LessonPlanModel._meta.get_field(
            "subject"
        ).choices,
        "class_level_options": LessonPlanModel.CLASS_LEVEL_CHOICES,
        "term_options": LessonPlanModel.TERM_CHOICES,
        "status_options": (("approved", "Approved"), ("pending", "Pending")),
        "active_page": "lesson_plan_dashboard",
        **page_context,
    }
    return render(request, "dashboard/research_lesson_dashboard.html", context)


@staff_member_required
def lesson_plan_dashboard_overview(request):
    total_lesson_plans = LessonPlanModel.objects.count()
    approved_lesson_plans = LessonPlanModel.objects.filter(
        is_approved=True
    ).count()
    pending_lesson_plans = LessonPlanModel.objects.filter(
        is_approved=False
    ).count()
    subject_statistics = (
        LessonPlanModel.objects
        .values('subject')
        .annotate(total=Count('id'))
        .order_by('-total')
    )
    context = {
        "dashboard_type": "lesson_plans",
        "dashboard_page": "overview",
        "total_lesson_plans": total_lesson_plans,
        "approved_lesson_plans": approved_lesson_plans,
        "pending_lesson_plans": pending_lesson_plans,
        "subject_statistics": subject_statistics,
        "active_page": "lesson_plan_dashboard_overview",
    }
    return render(request, "dashboard/research_lesson_dashboard.html", context)


@staff_member_required
def upload_action_research(request):
    form = ActionResearchUploadForm()

    if request.method == "POST":
        form = ActionResearchUploadForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Action research uploaded successfully.")
            return redirect("upload_action_research")
        messages.error(request, "Please correct the action research form errors.")

    return render(
        request,
        "dashboard/research_lesson_dashboard.html",
        {
            "upload_form": form,
            "upload_title": "Upload Action Research",
            "upload_description": "Add a research document to CollegeBox.",
            "upload_button_label": "Upload Research",
            "dashboard_type": "research",
            "active_page": "upload_action_research",
        },
    )


@staff_member_required
def edit_action_research(request, pk):
    research = get_object_or_404(ActionResearchModel, pk=pk)
    if request.method == "POST":
        form = ActionResearchEditForm(
            request.POST,
            request.FILES,
            instance=research,
        )
        if form.is_valid():
            form.save()
            messages.success(request, "Action research updated successfully.")
            return redirect("action_research_dashboard")
        messages.error(request, "Please correct the action research form errors.")
    else:
        form = ActionResearchEditForm(instance=research)

    return render(
        request,
        "dashboard/research_lesson_dashboard.html",
        {
            "upload_form": form,
            "upload_title": "Edit Action Research",
            "upload_description": "Update this research document and its approval status.",
            "upload_button_label": "Save Changes",
            "dashboard_type": "research",
            "active_page": "edit_action_research",
        },
    )


@staff_member_required
def upload_lesson_plan(request):
    form = LessonPlanUploadForm()

    if request.method == "POST":
        form = LessonPlanUploadForm(request.POST, request.FILES)
        if form.is_valid():
            lesson_plan = form.save(commit=False)
            lesson_plan.uploaded_by = (
                request.user.get_full_name() or request.user.get_username()
            )
            lesson_plan.save()
            messages.success(request, "Lesson plan uploaded successfully.")
            return redirect("upload_lesson_plan")
        messages.error(request, "Please correct the lesson plan form errors.")

    return render(
        request,
        "dashboard/research_lesson_dashboard.html",
        {
            "upload_form": form,
            "upload_title": "Upload Lesson Plan",
            "upload_description": "Add a lesson plan with its teaching details.",
            "upload_button_label": "Upload Lesson Plan",
            "dashboard_type": "lesson_plans",
            "active_page": "upload_lesson_plan",
        },
    )


@staff_member_required
def edit_lesson_plan(request, pk):
    lesson_plan = get_object_or_404(LessonPlanModel, pk=pk)
    if request.method == "POST":
        form = LessonPlanEditForm(
            request.POST,
            request.FILES,
            instance=lesson_plan,
        )
        if form.is_valid():
            form.save()
            messages.success(request, "Lesson plan updated successfully.")
            return redirect("lesson_plan_dashboard")
        messages.error(request, "Please correct the lesson plan form errors.")
    else:
        form = LessonPlanEditForm(instance=lesson_plan)

    return render(
        request,
        "dashboard/research_lesson_dashboard.html",
        {
            "upload_form": form,
            "upload_title": "Edit Lesson Plan",
            "upload_description": "Update this lesson plan and its approval status.",
            "upload_button_label": "Save Changes",
            "dashboard_type": "lesson_plans",
            "active_page": "edit_lesson_plan",
        },
    )


def home(request):
     return render(request, "pages/index.html")
         
def custom_404_view(request, exception=None):
    return render(request, '404.html', status=404)

handler404 = custom_404_view

def search_model_fields(model, query):
    annotations = {}
    search_filter = Q()

    for index, field in enumerate(model._meta.concrete_fields):
        if field.is_relation:
            continue

        annotation_name = f"_search_field_{index}"
        annotations[annotation_name] = Cast(
            F(field.name),
            output_field=CharField(),
        )
        search_filter |= Q(**{f"{annotation_name}__icontains": query})

        if field.get_internal_type() == "DecimalField":
            try:
                decimal_query = Decimal(query)
            except InvalidOperation:
                pass
            else:
                if decimal_query.is_finite():
                    search_filter |= Q(**{field.name: decimal_query})

        if field.get_internal_type() == "BooleanField":
            boolean_query = {"true": True, "false": False}.get(query.casefold())
            if boolean_query is not None:
                search_filter |= Q(**{field.name: boolean_query})

    return model.objects.annotate(**annotations).filter(search_filter)


def search_files(request, category=""):
    query = category or request.POST.get('q', '').strip()
    scope = request.POST.get('scope', 'all')
    if scope not in {'all', 'action_research', 'lesson_plan'}:
        scope = 'all'

    if not query:
        return redirect('home')

    uploaded_files = ActionResearchModel.objects.none()
    if scope in {'all', 'action_research'}:
        uploaded_files = search_model_fields(ActionResearchModel, query)

    lesson_plans = LessonPlanModel.objects.none()
    if scope in {'all', 'lesson_plan'}:
        lesson_plans = search_model_fields(LessonPlanModel, query)

    return render(request, "pages/search_results.html", {
        "query": query,
        "uploaded_files": uploaded_files,
        "lesson_plans": lesson_plans,
    })

def field_topics(request,field):
    all_topics = ActionResearchModel.objects.filter(
        Q(subject__icontains=field)
        ).order_by('-date_uploaded')
    
    return render(request, "pages/field_topics.html", {
        "all_topics": all_topics,
        "field": field
    })

def under_development_view(request):
    html = """
    <html>
        <head>
            <title>Under Development</title>
        </head>
        <body style="font-family: Arial; text-align: center; margin-top: 100px;">
        <h1>Sorry!!!</h1>
            <h2>This resource is still under development. Please check back later.</h2>
            <button onclick="window.history.back()" style="padding: 10px 20px; font-size: 16px; cursor: pointer;">
                Go Back
            </button>
        </body>
    </html>
    """
    return HttpResponse(html)

def about_view(request):
    return render(request, "pages/about.html")

def donate_view(request):
    if request.method == "POST":
        messages.success(request, "Thank you for your donation!")
        return redirect("donate")
    return render(request, "pages/donate.html")

def contact_view(request):
    if request.method == 'POST':
        messages.success(request, "Your message has been sent!")
        return redirect('contact')

    return render(request, 'pages/contact.html')

def has_purchased(user, item_type, item_id):
    """
    Check whether a user has successfully purchased a document.
    """

    filters = {
        'user': user,
        'status': 'PAID',
    }

    if item_type == 'action_research':
        filters['action_research_id'] = item_id

    elif item_type == 'lesson_plan':
        filters['lesson_plan_id'] = item_id

    else:
        return False

    return PurchaseModel.objects.filter(**filters).exists()

PAYSTACK_INITIALIZE_URL = "https://api.paystack.co/transaction/initialize"
PAYSTACK_VERIFY_URL = "https://api.paystack.co/transaction/verify/"

@login_required
def start_paystack_payment(request, item_type, item_id):
    if item_type == "action_research":
        model = ActionResearchModel
    elif item_type == "lesson_plan":
        model = LessonPlanModel
    else:
        messages.error(request, "Invalid purchase.")
        return redirect("home")

    item = get_object_or_404(model, pk=item_id)

    if has_purchased(request.user, item_type, item.pk):
        messages.success(request, "You already own this item.")
        return redirect(
            "view_or_download_any_file",
            status=item_type,
            pk=item.pk
        )
       

    if item.price <= Decimal("0.00"):
        return redirect(
            "view_or_download_any_file",
            status=item_type,
            pk=item.pk
        )

    email = request.user.email
    if not email:
        messages.error(
            request,
            "Please add an email address to your account before purchasing."
        )
        return redirect("my_store")

    if (
        item.file
        and item.file.name.lower().endswith(".pdf")
        and not (
            request.user.first_name.strip()
            and request.user.last_name.strip()
        )
    ):
        messages.error(
            request,
            "Please complete your first and last name before purchasing "
            "a PDF so we can personalize your copy."
        )
        return redirect("home")

    if not settings.PAYSTACK_SECRET_KEY:
        messages.error(request, "Payment configuration is unavailable.")
        return redirect("home")

    amount_in_pesewas = int(item.price * 100)

    reference = f"AR-{uuid.uuid4().hex}"

    purchase = PurchaseModel.objects.create(
        user=request.user,
        action_research=item if item_type == "action_research" else None,
        lesson_plan=item if item_type == "lesson_plan" else None,
        amount=item.price,
        reference=reference,
        status="PENDING",
    )

    callback_url = request.build_absolute_uri(
        reverse("paystack_callback")
    )

    headers = {
        "Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "email": email,
        "amount": amount_in_pesewas,
        "currency": "GHS",
        "reference": reference,
        "callback_url": callback_url,
        "metadata": {
            "purchase_reference": reference,
            "user_id": request.user.pk,
            "item_type": item_type,
            "item_id": item.pk,
        },
    }

    try:
        response = requests.post(
            PAYSTACK_INITIALIZE_URL,
            headers=headers,
            json=payload,
            timeout=30,
        )
        response_data = response.json()

        if response.status_code == 200 and response_data.get("status"):
            authorization_url = response_data["data"]["authorization_url"]
            return redirect(authorization_url)

        purchase.status = "FAILED"
        purchase.save(update_fields=["status"])

        messages.error(
            request,
            response_data.get("message", "Could not initialize payment.")
        )

    except requests.RequestException:
        # Keep the purchase pending: a timeout does not prove
        # that Paystack failed to initialize the transaction.
        messages.error(
            request,
            "We could not contact Paystack. Please check your store "
            "before trying again."
        )

    except (ValueError, KeyError, TypeError):
        purchase.status = "FAILED"
        purchase.save(update_fields=["status"])

        messages.error(
            request,
            "Paystack returned an unexpected response."
        )
    return redirect("my_store")

@login_required
def paystack_callback(request):
    reference = request.GET.get("reference")

    if not reference:
        messages.error(request, "Payment reference is missing.")
        return redirect("my_store")

    purchase = get_object_or_404(
        PurchaseModel,
        reference=reference,
        user=request.user,
    )

    if purchase.status == "PAID":
        item = purchase.action_research or purchase.lesson_plan
        item_type = (
            "action_research"
            if purchase.action_research_id
            else "lesson_plan"
        )
        return view_or_download_any_file(
            request,
            pk=item.pk,
            status=item_type,
            force_download=True,
        )

    headers = {
        "Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}",
    }

    try:
        response = requests.get(
            f"{PAYSTACK_VERIFY_URL}{reference}",
            headers=headers,
            timeout=30,
        )
        result = response.json()

    except (requests.RequestException, ValueError):
        messages.error(
            request,
            "We could not verify your payment. Please check your store "
            "again shortly."
        )
        return redirect("my_store")

    if response.status_code != 200 or not result.get("status"):
        messages.error(request, "Payment verification failed.")
        return redirect("my_store")

    payment_data = result.get("data", {})

    expected_amount = int(purchase.amount * 100)

    payment_is_valid = (
        payment_data.get("status") == "success"
        and payment_data.get("reference") == purchase.reference
        and payment_data.get("amount") == expected_amount
        and payment_data.get("currency") == "GHS"
    )

    if not payment_is_valid:
        purchase.status = "FAILED"
        purchase.save(update_fields=["status"])

        messages.error(
            request,
            "Payment was not successful or the payment details did not match."
        )
        return redirect("my_store")

    newly_paid = False
    with transaction.atomic():
        locked_purchase = PurchaseModel.objects.select_for_update().get(
            pk=purchase.pk
        )

        if locked_purchase.status != "PAID":
            locked_purchase.status = "PAID"
            locked_purchase.paid_at = timezone.now()
            locked_purchase.save(
                update_fields=["status", "paid_at"]
            )
            newly_paid = True

    item = purchase.action_research or purchase.lesson_plan
    item_type = (
        "action_research"
        if purchase.action_research_id
        else "lesson_plan"
    )

    delivery_response = view_or_download_any_file(
        request,
        pk=item.pk,
        status=item_type,
        force_download=True,
    )
    if delivery_response.status_code != 200:
        return delivery_response

    if newly_paid:
        store_url = request.build_absolute_uri(reverse("my_store"))
        recipient_name = request.user.first_name.strip() or "there"
        message = EmailMessage(
            subject=f"Your CollegeBox document: {item}",
            body=(
                f"Hello {recipient_name},\n\n"
                "Your payment was successful. Your document is attached "
                "to this email, and a download should start in your browser. "
                f"You can access it again any time from My Store: {store_url}\n\n"
                "Thank you for supporting CollegeBox."
            ),
            from_email=(
                settings.DEFAULT_FROM_EMAIL
                or settings.SERVER_EMAIL
                or "webmaster@localhost"
            ),
            to=[request.user.email],
        )
        message.attach(
            _document_download_name(item, item.price > 0),
            delivery_response.content,
            delivery_response.get(
                "Content-Type",
                "application/octet-stream",
            ),
        )

        try:
            email_sent = message.send(fail_silently=False)
        except (OSError, SMTPException):
            email_sent = 0

        if not email_sent:
            messages.error(
                request,
                "Payment succeeded, but we couldn't email your document. "
                "It is available in My Store. Call or WhatsApp "
                "0274206832 if you need help."
            )
            return delivery_response

    messages.success(
        request,
        "Payment successful. Your document has been emailed and is "
        "available in My Store."
    )
    return delivery_response

@login_required
def buy_action_research(request, pk):
    return start_paystack_payment(request, "action_research", pk)

@login_required
def buy_lesson_plan(request, pk):
    return start_paystack_payment(request, "lesson_plan", pk)


def personalize_pdf(
    pdf_bytes,
    customer_name,
    customer_email,
    add_watermark=False
):
    """
    Personalize populated NAME: and EMAIL: fields
    on the first page of a PDF.

    Optionally add a COLLEGEBOX watermark to every page.

    The original uploaded PDF is never modified.
    """

    document = fitz.open(
        stream=pdf_bytes,
        filetype="pdf"
    )

    try:
        if document.page_count == 0:
            return pdf_bytes

        page = document[0]

        replacements = {
            "name": f"Name: {customer_name.title()}",
            "email": f"Email: {customer_email}",
        }

        patterns = {
            "name": re.compile(
                r"^\s*Name\s*:\s*\S.*$",
                re.IGNORECASE
            ),
            "email": re.compile(
                r"^\s*Email\s*:\s*\S.*$",
                re.IGNORECASE
            ),
        }

        fields_to_replace = []
        found_fields = set()

        # Inspect text lines on page 1 only.
        page_data = page.get_text("dict")

        for block in page_data["blocks"]:

            if "lines" not in block:
                continue

            for line in block["lines"]:

                spans = line.get("spans", [])

                if not spans:
                    continue

                line_text = "".join(
                    span["text"] for span in spans
                ).strip()

                for field_name, pattern in patterns.items():

                    if (
                        field_name not in found_fields
                        and pattern.fullmatch(line_text)
                    ):
                        rect = fitz.Rect(line["bbox"])

                        font_size = max(
                            span.get("size", 11)
                            for span in spans
                        )

                        baseline = spans[0]["origin"][1]

                        line_center = (rect.x0 + rect.x1) / 2
                        page_center = page.rect.width / 2

                        is_centered = (
                            abs(line_center - page_center)
                            < page.rect.width * 0.12
                        )

                        fields_to_replace.append({
                            "field": field_name,
                            "rect": rect,
                            "baseline": baseline,
                            "font_size": font_size,
                            "centered": is_centered,
                            "new_text": replacements[field_name],
                        })

                        found_fields.add(field_name)

                        break

        # Remove the old text from the identified lines only.
        for field in fields_to_replace:

            rect = fitz.Rect(field["rect"])

            rect.x0 -= 1
            rect.y0 -= 1
            rect.x1 += 1
            rect.y1 += 1

            page.add_redact_annot(
                rect,
                fill=(1, 1, 1)
            )

        page.apply_redactions(
            images=0,
            graphics=0
        )

        # Insert the purchaser's details.
        for field in fields_to_replace:

            new_text = field["new_text"]
            font_size = field["font_size"]
            font_name = "tiro"

            text_width = fitz.get_text_length(
                new_text,
                fontname=font_name,
                fontsize=font_size
            )

            available_width = page.rect.width - 40

            if text_width > available_width:
                font_size *= available_width / text_width

            new_text_width = fitz.get_text_length(
                new_text,
                fontname=font_name,
                fontsize=font_size
            )

            if field["centered"]:
                x_position = (
                    page.rect.width - new_text_width
                ) / 2
            else:
                x_position = field["rect"].x0

            page.insert_text(
                (x_position, field["baseline"]),
                new_text,
                fontname=font_name,
                fontsize=font_size,
                color=(0, 0, 0),
            )

        # Add COLLEGEBOX watermark to every research page.
        if add_watermark:

            for watermark_page in document:

                page_width = watermark_page.rect.width
                page_height = watermark_page.rect.height

                watermark_text = "DO NOT SUBMIT THIS FILE AS YOUR PROJECT, ONLY LEARN FROM IT"
                watermark_font = "tiro"

                watermark_size = min(
                    page_width,
                    page_height
                ) * 0.03

                text_width = fitz.get_text_length(
                    watermark_text,
                    fontname=watermark_font,
                    fontsize=watermark_size
                )

                center_x = page_width / 2
                center_y = page_height / 2

                watermark_page.insert_text(
                    (
                        center_x - text_width / 2,
                        center_y
                    ),
                    watermark_text,
                    fontname=watermark_font,
                    fontsize=watermark_size,
                    color=(0.88, 0.88, 0.88),
                    morph=(
                        fitz.Point(center_x, center_y),
                        fitz.Matrix(45)
                    ),
                    overlay=False
                )

        # Return the newly generated PDF.
        return document.tobytes(
            garbage=4,
            deflate=True
        )

    finally:
        document.close()


def action_research_preview(request, pk):
    research = get_object_or_404(ActionResearchModel, pk=pk)
    return _document_payment_preview(request, research, "action_research")


def lesson_plan_preview(request, pk):
    lesson_plan = get_object_or_404(LessonPlanModel, pk=pk)
    return _document_payment_preview(request, lesson_plan, "lesson_plan")


def _document_payment_preview(request, document, item_type):
    if not document.file:
        return redirect("under_development")

    if document.price <= 0 or (
        request.user.is_authenticated
        and has_purchased(request.user, item_type, document.pk)
    ):
        return redirect(
            "view_or_download_any_file",
            status=item_type,
            pk=document.pk,
        )

    if item_type == "action_research":
        document_type = "Action Research"
        document_title = document.topic
        document_details = document.subject
        if document.researcher:
            document_details += f" · {document.researcher}"
        back_url = reverse("all_action_research")
        payment_url = reverse("buy_action_research", args=(document.pk,))
        back_label = "Back to Action Research"
    else:
        document_type = "Lesson Plan"
        document_title = document.indicator
        document_details = (
            f"{document.subject} · {document.class_level} · "
            f"{document.term} · Week {document.week}"
        )
        back_url = reverse("all_lesson_plan")
        payment_url = reverse("buy_lesson_plan", args=(document.pk,))
        back_label = "Back to Lesson Plans"

    return render(
        request,
        "pages/document_payment.html",
        {
            "document_type": document_type,
            "document_title": document_title,
            "document_details": document_details,
            "price": document.price,
            "back_url": back_url,
            "back_label": back_label,
            "payment_url": payment_url,
        },
    )


def _document_download_name(file_instance, is_paid_document):
    file_name = os.path.basename(file_instance.file.name)
    if is_paid_document and file_name.lower().endswith(".pdf"):
        name_without_extension, extension = os.path.splitext(file_name)
        return f"{name_without_extension}_personalized{extension}"
    return file_name


def view_or_download_any_file(request, pk, status, force_download=False):
    if status == "action_research":
        model = ActionResearchModel

    elif status == "lesson_plan":
        model = LessonPlanModel

    else:
        return redirect("under_development")

    file_instance = get_object_or_404(model, id=pk)

    if not file_instance.file:
        return redirect("under_development")

    is_paid_document = file_instance.price > 0

    if is_paid_document:

        if not request.user.is_authenticated:
            return redirect_to_login(
                request.get_full_path()
            )

        if not has_purchased(
            request.user,
            status,
            file_instance.pk
        ):

            if status == "action_research":
                return redirect(
                    "action_research_preview",
                    pk=file_instance.pk
                )

            return redirect(
                "lesson_plan_preview",
                pk=file_instance.pk
            )

    file_name = os.path.basename(
        file_instance.file.name
    )
    download_name = _document_download_name(
        file_instance,
        is_paid_document,
    )

    content_type, _ = mimetypes.guess_type(file_name)

    with file_instance.file.open("rb") as original_file:
        original_bytes = original_file.read()

    if (
        is_paid_document
        and file_name.lower().endswith(".pdf")
    ):

        customer_name = (
            f"{request.user.first_name} "
            f"{request.user.last_name}"
        ).strip()

        customer_email = request.user.email.strip()

        if not customer_name or not customer_email:

            messages.error(
                request,
                "Please complete your name and email address "
                "before accessing your purchased document."
            )

            return redirect("my_store")

        personalized_bytes = personalize_pdf(
            original_bytes,
            customer_name,
            customer_email,
            add_watermark=(status == "action_research")
        )

        response = HttpResponse(
            personalized_bytes,
            content_type="application/pdf"
        )

    else:
        response = HttpResponse(
            original_bytes,
            content_type=content_type or "application/octet-stream"
        )

    disposition = "attachment" if force_download else "inline"
    response["Content-Disposition"] = (
        f'{disposition}; filename="{download_name}"'
    )

    response["X-Content-Type-Options"] = "nosniff"

    return response

def Pricing(request):
    return render(request, "pages/price.html")

def File_detail(request, pk):
    file_instance = get_object_or_404(ActionResearchModel, id=pk)

    context = {
        "file": file_instance,
        "seo_title": f"{file_instance.topic} | CollegeBox",
        "seo_description": f"Action research on {file_instance.field} by {file_instance.researcher or 'an aspiring teacher trainee'}.",
        "seo_url": request.build_absolute_uri(),
    }

    return render(request, "pages/file_detail.html", context)

def lesson_plan_detail(request, pk):
    file_instance = get_object_or_404(LessonPlanModel, id=pk)

    context = {
        "file": file_instance,
        "seo_title": f"{file_instance.indicator} | CollegeBox",
        "seo_description": f"Action research on {file_instance.sub_strand} by {file_instance.uploaded_by or 'an aspiring teacher trainee'}.",
        "seo_url": request.build_absolute_uri(),
    }

    return render(request, "pages/file_detail.html", context)

def all_action_research(request):
    uploaded_files = list(
        ActionResearchModel.objects.all().order_by('?')
    )

    choice = random.choice(["topics", "projects"])

    trending_topics = (
        list(ActionResearchModel.objects.all().order_by('?'))[:2]
        if choice == "topics" else []
    )

    return render(request, "pages/action_research.html", {
        "uploaded_files": uploaded_files,
        "show_topics": choice == "topics",
        "trending_topics": trending_topics
    })
def all_lesson_plan(request):
    lesson_plans = LessonPlanModel.objects.all().order_by('-created_at')

    return render(
        request,
        'pages/lesson_plans.html',
        {'lesson_plans': lesson_plans}
    )

def load_more_files(request):
    limit = int(request.GET.get('limit', 5))
    files = list(ActionResearchModel.objects.all().order_by('?'))[:limit]

    data = serializers.serialize('json', files)
    return JsonResponse({'files': data})

def all_topics(request):
    subjects = ['Science','Mathematics','Computing','Technical','Social','English','French','Dagaare','OWOP','Native']
    grouped_files = {}

    for subject in subjects:
        grouped_files[subject] = ActionResearchModel.objects.filter(subject=subject).order_by('-date_uploaded')

    return render(request, "pages/all_topics.html", {
        "grouped_files": grouped_files
    })


