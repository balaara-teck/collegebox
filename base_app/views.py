import os
import re
import fitz
import random
import mimetypes
import uuid
import requests
from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core import serializers
from django.db import transaction
from django.db.models import CharField, F, Q, Count
from django.db.models.functions import Cast
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from .models import ActionResearchModel, LessonPlanModel, PurchaseModel
from .decorators import authentication_required
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.shortcuts import render, redirect
from .forms import (
    ActionResearchUploadForm,
    CompleteProfileForm,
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

        # If the user has no email, use Django Allauth's email management.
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

@staff_member_required
def dashboard(request):
    # Research statistics
    total_research = ActionResearchModel.objects.count()
    approved_research = ActionResearchModel.objects.filter(
        is_approved=True
    ).count()
    pending_research = ActionResearchModel.objects.filter(
        is_approved=False
    ).count()

    # Lesson plan statistics
    total_lesson_plans = LessonPlanModel.objects.count()
    approved_lesson_plans = LessonPlanModel.objects.filter(
        is_approved=True
    ).count()
    pending_lesson_plans = LessonPlanModel.objects.filter(
        is_approved=False
    ).count()

    # User statistics
    total_users = get_user_model().objects.count()

    # Research grouped by subject
    subject_statistics = (
        ActionResearchModel.objects
        .values('subject')
        .annotate(total=Count('id'))
        .order_by('-total')
    )

    # Recent uploads
    recent_research = ActionResearchModel.objects.order_by(
        '-date_uploaded'
    )[:6]

    recent_lesson_plans = LessonPlanModel.objects.order_by(
        '-created_at'
    )[:6]

    context = {
        'total_research': total_research,
        'approved_research': approved_research,
        'pending_research': pending_research,

        'total_lesson_plans': total_lesson_plans,
        'approved_lesson_plans': approved_lesson_plans,
        'pending_lesson_plans': pending_lesson_plans,

        'total_users': total_users,
        'subject_statistics': subject_statistics,

        'recent_research': recent_research,
        'recent_lesson_plans': recent_lesson_plans,
        'active_page': 'dashboard',
    }

    return render(request, 'dashboard/research_lesson_dashboard.html', context)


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
            "active_page": "upload_action_research",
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
            "active_page": "upload_lesson_plan",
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

    # Get search term from category link or search form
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
        amount = request.POST.get("amount")
        method = request.POST.get("method")

        # You can store, log, or email this info
        print(f"Received {amount} GHS via {method}")
        messages.success(request, "Thank you for your donation!")

        return redirect("donate")
    return render(request, "pages/donate.html")

def contact_view(request):
    if request.method == 'POST':
        name = request.POST.get("name")
        email = request.POST.get("email")
        message = request.POST.get("message")
        
        # You can process the data here (e.g., send email, save to DB)
        print(f"Name: {name}, Email: {email}, Message: {message}")
        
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
    # Select the correct model
    if item_type == "action_research":
        model = ActionResearchModel
    elif item_type == "lesson_plan":
        model = LessonPlanModel
    else:
        messages.error(request, "Invalid purchase.")
        return redirect("home")

    item = get_object_or_404(model, pk=item_id)

    # Check whether the user already owns this item
    if has_purchased(request.user, item_type, item.pk):
        messages.success(request, "You already own this item.")
        return redirect(
            "view_or_download_any_file",
            status=item_type,
            pk=item.pk
        )
       

    # Free items do not require payment
    if item.price <= Decimal("0.00"):
        return redirect(
            "view_or_download_any_file",
            status=item_type,
            pk=item.pk
        )

    # Paystack requires a customer email
    email = request.user.email
    if not email:
        print("system error has email")
        messages.error(
            request,
            "Please add an email address to your account before purchasing."
        )
        return redirect("my_store")

    if not settings.PAYSTACK_SECRET_KEY:
        messages.error(request, "Payment configuration is unavailable.")
        return redirect("home")

    # Convert Ghana cedis to pesewas
    amount_in_pesewas = int(item.price * 100)

    # Create a unique payment reference
    reference = f"AR-{uuid.uuid4().hex}"

    # Save the pending purchase before contacting Paystack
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
    print("system error has last")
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

    # Prevent processing the same successful payment twice
    if purchase.status == "PAID":
        item = purchase.action_research or purchase.lesson_plan
        item_type = (
            "action_research"
            if purchase.action_research_id
            else "lesson_plan"
        )
        return redirect(
            "view_or_download_any_file",
            status=item_type,
            pk=item.pk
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

    # Verify every important payment detail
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

    # Mark the purchase as paid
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

    item = purchase.action_research or purchase.lesson_plan
    item_type = (
        "action_research"
        if purchase.action_research_id
        else "lesson_plan"
    )

    messages.success(
        request,
        "Payment successful! You now have lifetime access to this item."
    )

    return redirect(
        "view_or_download_any_file",
        status=item_type,
        pk=item.pk
    )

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


# def view_or_download_any_file(request, pk, status):

    # Identify the document type
    if status == "action_research":
        model = ActionResearchModel

    elif status == "lesson_plan":
        model = LessonPlanModel

    else:
        return redirect("under_development")

    # Retrieve the document
    file_instance = get_object_or_404(model, id=pk)

    if not file_instance.file:
        return redirect("under_development")

    # Check whether the document requires payment
    if file_instance.price > 0:

        # Require login for paid documents
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())

        # Check whether this user has already paid
        if not has_purchased(request.user, status, file_instance.pk):

            # Redirect to the appropriate payment page
            if status == "action_research":
                return redirect("buy_action_research", pk=file_instance.pk)

            elif status == "lesson_plan":
                return redirect("buy_lesson_plan", pk=file_instance.pk)

    # Payment is not required, or the user has already paid.
    # Open the document.
    file_obj = file_instance.file.open('rb')

    file_name = os.path.basename(file_instance.file.name)

    content_type, _ = mimetypes.guess_type(file_name)

    response = FileResponse(
        file_obj,
        content_type=content_type or 'application/octet-stream'
    )

    response['Content-Disposition'] = (
        f'inline; filename="{file_name}"'
    )

    response['X-Content-Type-Options'] = 'nosniff'

    return response

def view_or_download_any_file(request, pk, status):

    # Identify the document type.
    if status == "action_research":
        model = ActionResearchModel

    elif status == "lesson_plan":
        model = LessonPlanModel

    else:
        return redirect("under_development")

    # Retrieve the document.
    file_instance = get_object_or_404(model, id=pk)

    if not file_instance.file:
        return redirect("under_development")

    # Determine whether this is a paid document.
    is_paid_document = file_instance.price > 0

    # Verify payment before allowing access.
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
                    "buy_action_research",
                    pk=file_instance.pk
                )

            return redirect(
                "buy_lesson_plan",
                pk=file_instance.pk
            )

    # Get the original filename.
    file_name = os.path.basename(
        file_instance.file.name
    )

    content_type, _ = mimetypes.guess_type(file_name)

    # Read the original file.
    with file_instance.file.open("rb") as original_file:
        original_bytes = original_file.read()

    # Personalize only paid PDFs.
    if (
        is_paid_document
        and file_name.lower().endswith(".pdf")
    ):

        customer_name = (
            f"{request.user.first_name} "
            f"{request.user.last_name}"
        ).strip()

        customer_email = request.user.email.strip()

        # Do not deliver an unpersonalized paid document
        # when the customer's details are incomplete.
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

        # Give the personalized copy a distinct filename.
        name_without_extension, extension = os.path.splitext(
            file_name
        )

        download_name = (
            f"{name_without_extension}_personalized{extension}"
        )

        response = HttpResponse(
            personalized_bytes,
            content_type="application/pdf"
        )

        response["Content-Disposition"] = (
            f'inline; filename="{download_name}"'
        )

    else:

        # Free documents retain their original contents.
        response = HttpResponse(
            original_bytes,
            content_type=content_type or "application/octet-stream"
        )

        response["Content-Disposition"] = (
            f'inline; filename="{file_name}"'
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


# @authentication_required(
#     message="Authentication required to access this page."
# )
def all_action_research(request):
    # Fetch all files in random order
    uploaded_files = list(
        ActionResearchModel.objects.all().order_by('?')
    )

    # Randomly decide whether to show topics or projects
    choice = random.choice(["topics", "projects"])

    # Randomly pick trending topics
    trending_topics = (
        list(ActionResearchModel.objects.all().order_by('?'))[:2]
        if choice == "topics" else []
    )

    return render(request, "pages/action_research.html", {
        "uploaded_files": uploaded_files,
        "show_topics": choice == "topics",
        "trending_topics": trending_topics
    })

# @authentication_required(
#     message="Authentication required to access this page."
# )
def all_lesson_plan(request):
    lesson_plans = LessonPlanModel.objects.all().order_by('-created_at')

    return render(
        request,
        'pages/lesson_plans.html',
        {'lesson_plans': lesson_plans}
    )

def load_more_files(request):
    
    limit = int(request.GET.get('limit', 5))
    offset = int(request.GET.get('offset', 0))

    # Randomize results each time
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


