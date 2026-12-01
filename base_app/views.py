from django.shortcuts import render,redirect,get_object_or_404
from .models import ActionResearchModel,LessonPlanModel
from django.http import FileResponse
import os
import random
from django.shortcuts import render, redirect
from django.contrib import messages
from django.http import HttpResponse
from django.http import HttpResponse
from django.db.models import Q  
from django.http import JsonResponse
from django.core import serializers 
from django.contrib.auth.decorators import login_required
from .decorators import authentication_required
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.db.models import Count
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from .models import PurchaseModel
import mimetypes
from django.shortcuts import get_object_or_404, redirect
from django.http import FileResponse
from django.contrib.auth.views import redirect_to_login
import uuid
import requests

from decimal import Decimal
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone



def has_purchased(user, item_type, item_id):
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

def payment_view(request):
    public_key = settings.PAYSTACK_PUBLIC_KEY
    secret_key = settings.PAYSTACK_SECRET_KEY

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
    }

    return render(request, 'dashboard/index.html', context)

def home(request):
     return render(request, "pages/index.html")
        

def upload_lesson_plan(request):
    if request.method == 'POST':
        lesson_plan = LessonPlan(
            title=request.POST.get('title'),
            subject=request.POST.get('subject'),
            class_level=request.POST.get('class_level'),
            term=request.POST.get('term'),
            week=request.POST.get('week'),
            strand=request.POST.get('strand'),
            sub_strand=request.POST.get('sub_strand'),
            topic=request.POST.get('topic'),
            duration=request.POST.get('duration'),
            lesson_plan_file=request.FILES.get('lesson_plan_file'),
        )

        lesson_plan.save()

        return redirect('lesson_plan_list')

    return render(
        request,
        'lesson_plans/upload_lesson_plan.html'
    )
 
def custom_404_view(request, exception=None):
    return render(request, 'pages/404.html', status=404)

handler404 = custom_404_view

def search_files(request, category=""):

    # Get search term from category link or search form
    query = category or request.POST.get('q', '').strip()

    if not query:
        return redirect('home')

    # Search Action Research
    uploaded_files = ActionResearchModel.objects.filter(
        Q(topic__icontains=query) |
        Q(researcher__icontains=query) |
        Q(subject__icontains=query)
    )

    # Search Lesson Plans
    lesson_plans = LessonPlanModel.objects.filter(
        Q(subject__icontains=query) |
        Q(class_level__icontains=query) |
        Q(term__icontains=query) |
        Q(strand__icontains=query) |
        Q(sub_strand__icontains=query) 
        
    )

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


def has_purchased(user, item_type, item_id):
    filters = {
        "user": user,
        "status": "PAID",
    }

    if item_type == "action_research":
        filters["action_research_id"] = item_id
    elif item_type == "lesson_plan":
        filters["lesson_plan_id"] = item_id
    else:
        return False

    return PurchaseModel.objects.filter(**filters).exists()


@login_required
def start_paystack_payment(request, item_type, item_id):
    # Select the correct model
    if item_type == "action_research":
        model = ActionResearchModel
        print("is action research")
    elif item_type == "lesson_plan":
        print("is lesson plan")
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
    print("Has bought")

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


def view_or_download_any_file(request, pk, status):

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


@authentication_required(
    message="Authentication required to access this page."
)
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

@authentication_required(
    message="Authentication required to access this page."
)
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

    return render(request, "pages\all_topics.html", {
        "grouped_files": grouped_files
    })


