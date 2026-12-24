import os
import secrets
import logging
logger = logging.getLogger(__name__)
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib import messages
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db.models import Q
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .models import (
    Company, Job, Application, Announcement,
    AptitudeTest, AptitudeQuestion, AptitudeAttempt, ContactMessage,
    Profile, ResumeAnalysis,
)
from .forms import RegisterForm, ApplicationForm, ContactForm, ProfileForm, ResumeAnalysisForm
from .services.resume_analyzer import (
    ResumeExtractionError,
    ResumeValidationError,
    analyze_resume,
)


# ---------------------------------------------------------------------------
# HOME
# ---------------------------------------------------------------------------

def home(request):
    total_students = Profile.objects.count()

    placed_students = Application.objects.filter(
        status='SELECTED'
    ).values('applicant_id').distinct().count()

    placement_rate = round(
        (placed_students / total_students) * 100
    ) if total_students else 0

    context = {
        'total_companies': Company.objects.count(),
        'total_jobs': Job.objects.filter(is_active=True).count(),
        'placed_students': placed_students,
        'placement_rate': placement_rate,
        'featured_companies': Company.objects.filter(
            is_featured=True
        )[:6] or Company.objects.all()[:6],
        'latest_jobs': Job.objects.filter(
            is_active=True
        ).select_related('company')[:4],
        'announcements': Announcement.objects.all()[:3],
    }

    return render(request, 'portal/home.html', context)


# ---------------------------------------------------------------------------
# ABOUT
# ---------------------------------------------------------------------------

def about(request):
    total_students = Profile.objects.count()

    placed_students = Application.objects.filter(
        status='SELECTED'
    ).values('applicant_id').distinct().count()

    placement_rate = round(
        (placed_students / total_students) * 100
    ) if total_students else 0

    context = {
        'total_companies': Company.objects.count(),
        'total_jobs': Job.objects.filter(is_active=True).count(),
        'placed_students': placed_students,
        'placement_rate': placement_rate,
        'total_students': total_students,
    }

    return render(request, 'portal/about.html', context)
# ---------------------------------------------------------------------------
# COMPANIES (list, search, filter)
# ---------------------------------------------------------------------------
def companies(request):
    qs = Company.objects.all()
    query = request.GET.get('q', '').strip()
    industry = request.GET.get('industry', '').strip()

    if query:
        qs = qs.filter(Q(name__icontains=query) | Q(location__icontains=query))
    if industry:
        qs = qs.filter(industry=industry)

    paginator = Paginator(qs, 9)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'industries': Company.INDUSTRY_CHOICES,
        'query': query,
        'selected_industry': industry,
    }
    return render(request, 'portal/companies.html', context)


def company_detail(request, slug):
    company = get_object_or_404(Company, slug=slug)
    jobs = company.jobs.filter(is_active=True)
    return render(request, 'portal/company_detail.html', {'company': company, 'jobs': jobs})


# ---------------------------------------------------------------------------
# JOB OPPORTUNITIES (search, filter, pagination)
# ---------------------------------------------------------------------------
def opportunities(request):
    qs = Job.objects.filter(is_active=True).select_related('company')

    query = request.GET.get('q', '').strip()
    location = request.GET.get('location', '').strip()
    job_type = request.GET.get('job_type', '').strip()
    experience = request.GET.get('experience', '').strip()

    if query:
        qs = qs.filter(Q(title__icontains=query) | Q(skills__icontains=query) | Q(company__name__icontains=query))
    if location:
        qs = qs.filter(location__icontains=location)
    if job_type:
        qs = qs.filter(job_type=job_type)
    if experience:
        qs = qs.filter(experience__icontains=experience)

    paginator = Paginator(qs, 6)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'job_types': Job.JOB_TYPE_CHOICES,
        'query': query,
        'location': location,
        'job_type': job_type,
        'experience': experience,
    }
    return render(request, 'portal/opportunities.html', context)


# ---------------------------------------------------------------------------
# APPLY JOB
# ---------------------------------------------------------------------------
@login_required
def apply_job(request, slug):
    job = get_object_or_404(Job, slug=slug, is_active=True)
    already_applied = Application.objects.filter(applicant=request.user, job=job).exists()

    if request.method == 'POST' and not already_applied:
        form = ApplicationForm(request.POST, request.FILES)
        if form.is_valid():
           application = form.save(commit=False)
           application.applicant = request.user
           application.job = job
           application.resume = None
           application.save()
           messages.success(request, "Your application has been submitted successfully!")
           return redirect('apply_job', slug=slug)
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        initial = {
            'full_name': request.user.get_full_name() or request.user.username,
            'email': request.user.email,
        }
        form = ApplicationForm(initial=initial)

    context = {'job': job, 'form': form, 'already_applied': already_applied}
    return render(request, 'portal/apply_job.html', context)


# ---------------------------------------------------------------------------
# DASHBOARD
# ---------------------------------------------------------------------------
@login_required
def dashboard(request):
    applications = Application.objects.filter(
        applicant=request.user
    ).select_related('job', 'job__company')

    aptitude_attempts = AptitudeAttempt.objects.filter(
        student=request.user
    ).select_related('test').order_by('-attempted_on')

    resume_analyses = ResumeAnalysis.objects.filter(
        student=request.user
    ).select_related('target_job', 'target_job__company')

    context = {
        'applications': applications[:5],
        'total_applications': applications.count(),
        'shortlisted_count': applications.filter(
            status='SHORTLISTED'
        ).count(),
        'selected_count': applications.filter(
            status='SELECTED'
        ).count(),
        'upcoming_tests': AptitudeTest.objects.filter(
            is_active=True
        )[:3],
        'announcements': Announcement.objects.all()[:4],
        'latest_jobs': Job.objects.filter(is_active=True)[:4],

        # Aptitude test statistics
        'aptitude_attempts': aptitude_attempts,
        'total_tests_attended': aptitude_attempts.count(),
        'aptitude_best_score': max(
            (a.percentage for a in aptitude_attempts),
            default=0
        ),

        # Resume Analyzer statistics
        'latest_resume_analysis': resume_analyses.first(),
        'recent_resume_analyses': resume_analyses[:3],
        'resume_analyses_count': resume_analyses.count(),
    }

    return render(request, 'portal/dashboard.html', context)

# ---------------------------------------------------------------------------
# ADMIN DASHBOARD
# ---------------------------------------------------------------------------

@staff_member_required(login_url='login')
def admin_dashboard(request):

    context = {
        'total_students': Profile.objects.count(),
        'total_companies': Company.objects.count(),
        'total_jobs': Job.objects.count(),
        'total_applications': Application.objects.count(),
        'total_announcements': Announcement.objects.count(),

        'recent_jobs': Job.objects.select_related(
            'company'
        ).order_by('-id')[:5],

        'recent_applications': Application.objects.select_related(
            'applicant', 'job', 'job__company'
        ).order_by('-id')[:5],
    }

    return render(
        request,
        'portal/admin_dashboard.html',
        context
    )
# ---------------------------------------------------------------------------
# MY APPLICATIONS
# ---------------------------------------------------------------------------
@login_required
def my_applications(request):
    applications = Application.objects.filter(
        applicant=request.user
    ).select_related(
        'job', 'job__company'
    ).order_by('-id')

    context = {
        'applications': applications,
        'total_applications': applications.count(),
        'shortlisted_count': applications.filter(
            status='SHORTLISTED'
        ).count(),
        'selected_count': applications.filter(
            status='SELECTED'
        ).count(),
        'rejected_count': applications.filter(
            status='REJECTED'
        ).count(),
    }

    return render(
        request,
        'portal/my_applications.html',
        context
    )


# ---------------------------------------------------------------------------
# AUTH: LOGIN / LOGOUT / REGISTER
# ---------------------------------------------------------------------------
def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    next_url = request.POST.get('next') or request.GET.get('next', '')

    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            if not request.POST.get('remember_me'):
                request.session.set_expiry(0)
            messages.success(request, f"Welcome back, {user.first_name or user.username}!")
            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return redirect('dashboard')
        else:
            messages.error(request, "Invalid username or password.")
    else:
        form = AuthenticationForm()
    return render(request, 'portal/login.html', {'form': form, 'next': next_url})


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out successfully.")
    return redirect('home')


def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            Profile.objects.create(user=user)
            login(request, user)
            messages.success(request, "Account created successfully! Welcome to PlacePro.")
            return redirect('dashboard')
        else:
            messages.error(request, "Please fix the errors below.")
    else:
        form = RegisterForm()
    return render(request, 'portal/register.html', {'form': form})


# ---------------------------------------------------------------------------
# CONTACT
# ---------------------------------------------------------------------------
def contact(request):
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Thanks for reaching out! We'll get back to you soon.")
            return redirect('contact')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = ContactForm()
    return render(request, 'portal/contact.html', {'form': form})


# ---------------------------------------------------------------------------
# ANNOUNCEMENTS
# ---------------------------------------------------------------------------
def announcements(request):
    all_announcements = Announcement.objects.all()
    return render(request, 'portal/announcements.html', {'announcements': all_announcements})


# ---------------------------------------------------------------------------
# APTITUDE TESTS
# ---------------------------------------------------------------------------

# APTITUDE TEST LIST
@login_required
def aptitude_tests(request):
    tests = AptitudeTest.objects.filter(is_active=True)
    return render(
        request,
        'portal/aptitude_tests.html',
        {'tests': tests}
    )


# START AND SUBMIT TEST
@login_required
def aptitude_test_detail(request, test_id):
    test = get_object_or_404(
        AptitudeTest,
        id=test_id,
        is_active=True
    )
    questions = test.questions.all()

    if not questions.exists():
        messages.warning(request, "Questions have not been added to this test yet.")
        return redirect('aptitude_tests')

    token_key = f"aptitude_token_{test.id}"
    last_attempt_key = f"aptitude_last_attempt_{test.id}"

    if request.method == 'POST':
        posted_token = request.POST.get('submit_token', '')
        expected_token = request.session.get(token_key)

        # Prevent duplicate submission from double-clicks while still allowing retakes
        if not expected_token or posted_token != expected_token:
            last_attempt_id = request.session.get(last_attempt_key)
            if last_attempt_id:
                return redirect('aptitude_result', attempt_id=last_attempt_id)
            return redirect('aptitude_test_detail', test_id=test.id)

        request.session.pop(token_key, None)

        score = 0
        submitted_answers = {}

        for question in questions:
            selected = request.POST.get(
                f'question_{question.id}', ''
            )
            if selected not in ('A', 'B', 'C', 'D'):
                selected = ''

            submitted_answers[str(question.id)] = selected

            if selected and selected == question.correct_answer:
                score += 1

        attempt = AptitudeAttempt.objects.create(
            student=request.user,
            test=test,
            score=score,
            total_marks=questions.count(),
            answers=submitted_answers,
        )
        request.session[last_attempt_key] = attempt.id

        return redirect(
            'aptitude_result',
            attempt_id=attempt.id
        )

    submit_token = secrets.token_urlsafe(16)
    request.session[token_key] = submit_token

    return render(
        request,
        'portal/aptitude_test_detail.html',
        {'test': test, 'questions': questions, 'submit_token': submit_token}
    )


# SHOW RESULT
@login_required
def aptitude_result(request, attempt_id):
    attempt = get_object_or_404(
        AptitudeAttempt,
        id=attempt_id,
        student=request.user
    )

    return render(
        request,
        'portal/aptitude_result.html',
        {'attempt': attempt}
    )


# ---------------------------------------------------------------------------
# PROFILE
# ---------------------------------------------------------------------------

@login_required
def profile_view(request):
    profile_obj, created = Profile.objects.get_or_create(
        user=request.user
    )

    if request.method == "POST":
        form = ProfileForm(
            request.POST,
            request.FILES,
            instance=profile_obj
        )

        if form.is_valid():
            profile = form.save(commit=False)

            # Avoid saving uploaded files to Vercel filesystem
            profile.resume = None
            profile.profile_picture = None

            profile.save()

            messages.success(
                request,
                "Your profile details have been updated successfully!"
            )
            return redirect('profile')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = ProfileForm(instance=profile_obj)

    return render(request, 'profile.html', {
        'form': form,
        'profile': profile_obj,
    })



# ---------------------------------------------------------------------------
# AI RESUME ANALYZER
# ---------------------------------------------------------------------------
@login_required
def resume_analyzer(request):
    profile_obj, _ = Profile.objects.get_or_create(user=request.user)
    analyses = ResumeAnalysis.objects.filter(student=request.user).select_related('target_job', 'target_job__company')

    if request.method == 'POST':
        form = ResumeAnalysisForm(request.POST, request.FILES, profile=profile_obj)
        if form.is_valid():
            uploaded = form.cleaned_data.get('resume_file')
            use_profile = form.cleaned_data.get('use_profile_resume')
            target_job = form.cleaned_data.get('target_job')
            target_role = form.cleaned_data.get('target_role', '').strip()
            job_description = form.cleaned_data.get('job_description', '').strip()

            try:
                if uploaded:
                    original_filename = os.path.basename(uploaded.name)
                    raw_bytes = uploaded.read()
                else:
                    original_filename = os.path.basename(profile_obj.resume.name)
                    with profile_obj.resume.open('rb') as fp:
                        raw_bytes = fp.read()

                result = analyze_resume(
                    raw_bytes=raw_bytes,
                    filename=original_filename,
                    target_job=target_job,
                    target_role=target_role,
                    job_description=job_description,
                )

                analysis = ResumeAnalysis(
                    student=request.user,
                    original_filename=original_filename,
                    file_type=result.file_type,
                    target_job=target_job,
                    target_role=target_role or (target_job.title if target_job else ''),
                    job_description=job_description,
                    extracted_text=result.extracted_text,
                    word_count=result.word_count,
                    ats_score=result.ats_score,
                    job_match_score=result.job_match_score,
                    ats_breakdown=result.ats_breakdown,
                    technical_skills=result.technical_skills,
                    soft_skills=result.soft_skills,
                    matched_skills=result.matched_skills,
                    missing_skills=result.missing_skills,
                    strengths=result.strengths,
                    weaknesses=result.weaknesses,
                    suggestions=result.suggestions,
                    summary=result.summary,
                    analysis_source=result.analysis_source,
                    ai_status_note=result.ai_status_note,
                )
                analysis.save()

                messages.success(request, 'Resume analysis completed!')
                return redirect('resume_analysis_detail', analysis_id=analysis.id)

            except (ResumeValidationError, ResumeExtractionError) as exc:
                form.add_error('resume_file', str(exc))
                messages.error(request, str(exc))
            except OSError as exc:
                logger.exception("Resume Analyzer file operation failed")
                messages.error(
                    request,
                    f'Resume file operation failed: {exc.__class__.__name__}'
    )
        else:
            messages.error(request, 'Please check the form errors below.')
    else:
        initial = {}
        job_id = request.GET.get('job')
        if job_id and job_id.isdigit():
            initial['target_job'] = Job.objects.filter(id=int(job_id), is_active=True).first()
        form = ResumeAnalysisForm(initial=initial, profile=profile_obj)

    return render(request, 'portal/resume_analyzer.html', {
        'form': form,
        'profile': profile_obj,
        'analyses': analyses[:10],
        'latest_analysis': analyses.first(),
    })


@login_required
def resume_analysis_detail(request, analysis_id):
    analysis = get_object_or_404(
        ResumeAnalysis.objects.select_related('target_job', 'target_job__company'),
        id=analysis_id,
        student=request.user,
    )
    history = ResumeAnalysis.objects.filter(student=request.user)[:8]
    return render(request, 'portal/resume_analysis_detail.html', {
        'analysis': analysis,
        'history': history,
    })


@login_required
@require_POST
def resume_analysis_delete(request, analysis_id):
    analysis = get_object_or_404(ResumeAnalysis, id=analysis_id, student=request.user)
    if analysis.resume_file:
        analysis.resume_file.delete(save=False)
    analysis.delete()
    messages.info(request, 'Resume analysis entry deleted.')
    return redirect('resume_analyzer')


# ---------------------------------------------------------------------------
# CUSTOM 404
# ---------------------------------------------------------------------------
def custom_404(request, exception=None):
    return render(request, 'portal/404.html', status=404)
