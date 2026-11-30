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
from django.shortcuts import render

from base_app.models import ActionResearchModel


from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.db.models import Count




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
     return render(request, "index.html")
        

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
    return render(request, '404.html', status=404)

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

    return render(request, "search_results.html", {
        "query": query,
        "uploaded_files": uploaded_files,
        "lesson_plans": lesson_plans,
    })

def field_topics(request,field):
    all_topics = ActionResearchModel.objects.filter(
        Q(subject__icontains=field)
        ).order_by('-date_uploaded')
    
    return render(request, "field_topics.html", {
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
    return render(request, "about.html")

def donate_view(request):
    if request.method == "POST":
        amount = request.POST.get("amount")
        method = request.POST.get("method")

        # You can store, log, or email this info
        print(f"Received {amount} GHS via {method}")
        messages.success(request, "Thank you for your donation!")

        return redirect("donate")
    return render(request, "donate.html")

def contact_view(request):
    if request.method == 'POST':
        name = request.POST.get("name")
        email = request.POST.get("email")
        message = request.POST.get("message")
        
        # You can process the data here (e.g., send email, save to DB)
        print(f"Name: {name}, Email: {email}, Message: {message}")
        
        messages.success(request, "Your message has been sent!")
        return redirect('contact')

    return render(request, 'contact.html')

def view_or_download_any_file(request, pk,status):

    file_instance = get_object_or_404(ActionResearchModel if status=="action_research" else LessonPlanModel, id=pk)
    if not file_instance.file:
        return redirect("under_development")
    file_path = file_instance.file.path
    file_name = file_instance.file.name
    file_ext = os.path.splitext(file_name)[1].lower()

    mime_types = {
        '.pdf': 'application/pdf',
    }

    response = FileResponse(open(file_path, 'rb'), content_type=mime_types.get(file_ext, 'application/octet-stream'))
    
    response['Content-Disposition'] = f'inline; filename="{file_name}"'
    response['X-Content-Type-Options'] = 'nosniff' 
   
    return response

def Pricing(request):
    return render(request, "price.html")

def File_detail(request, pk):
    file_instance = get_object_or_404(ActionResearchModel, id=pk)

    context = {
        "file": file_instance,
        "seo_title": f"{file_instance.topic} | CollegeBox",
        "seo_description": f"Action research on {file_instance.field} by {file_instance.researcher or 'an aspiring teacher trainee'}.",
        "seo_url": request.build_absolute_uri(),
    }

    return render(request, "file_detail.html", context)

def lesson_plan_detail(request, pk):
    file_instance = get_object_or_404(LessonPlanModel, id=pk)

    context = {
        "file": file_instance,
        "seo_title": f"{file_instance.indicator} | CollegeBox",
        "seo_description": f"Action research on {file_instance.sub_strand} by {file_instance.uploaded_by or 'an aspiring teacher trainee'}.",
        "seo_url": request.build_absolute_uri(),
    }

    return render(request, "file_detail.html", context)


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

    return render(request, "action_research.html", {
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
        'lesson_plans.html',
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

    return render(request, "all_topics.html", {
        "grouped_files": grouped_files
    })


