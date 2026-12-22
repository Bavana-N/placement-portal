import io
import json
import shutil
import tempfile
from unittest.mock import MagicMock, patch

from docx import Document
from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import (
    Announcement, Application, AptitudeAttempt, AptitudeQuestion,
    AptitudeTest, Company, ContactMessage, Job, Profile, ResumeAnalysis,
)
from .services.resume_analyzer import (
    ResumeExtractionError,
    ResumeValidationError,
    analyze_resume,
)


class Phase1BugFixTests(TestCase):
    def setUp(self):
        self.temp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp_media, True)
        self.company = Company.objects.create(
            name='Acme Corp',
            industry='PRODUCT',
            location='Bangalore, India',
            is_featured=True,
        )
        self.job = Job.objects.create(
            company=self.company,
            title='Software Engineer',
            location='Bangalore, India',
            job_type='FULL_TIME',
            experience='0-2 Yrs',
            salary_min=8,
            salary_max=12,
            skills='Python, Django, SQL',
            description='Build web applications.',
        )
        self.test_obj = AptitudeTest.objects.create(
            title='Python Basics',
            category='CODING',
            difficulty='EASY',
            total_questions=2,
            duration_minutes=15,
            is_active=True,
        )
        self.q1 = AptitudeQuestion.objects.create(
            test=self.test_obj,
            question_text='What is 2 + 2?',
            option_a='3',
            option_b='4',
            option_c='5',
            option_d='6',
            correct_answer='B',
        )
        self.q2 = AptitudeQuestion.objects.create(
            test=self.test_obj,
            question_text='What is 3 + 3?',
            option_a='5',
            option_b='6',
            option_c='7',
            option_d='8',
            correct_answer='B',
        )

    def test_public_pages_return_200(self):
        urls = [
            reverse('home'),
            reverse('about'),
            reverse('companies'),
            reverse('company_detail', kwargs={'slug': self.company.slug}),
            reverse('opportunities'),
            reverse('announcements'),
            reverse('contact'),
            reverse('login'),
            reverse('register'),
        ]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, f'Failed on {url}')

    def test_register_renders_single_email_field(self):
        response = self.client.get(reverse('register'))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertEqual(html.count('name="email"'), 1)

    def test_login_supports_next_redirect_and_remember_me(self):
        user = User.objects.create_user(username='student1', password='Password123!')
        Profile.objects.create(user=user)
        target = reverse('aptitude_tests')

        response = self.client.post(
            f"{reverse('login')}?next={target}",
            {'username': 'student1', 'password': 'Password123!'},
        )
        self.assertRedirects(response, target)
        self.assertTrue(self.client.session.get_expire_at_browser_close())

        self.client.logout()
        response_remember = self.client.post(
            reverse('login'),
            {'username': 'student1', 'password': 'Password123!', 'remember_me': 'on'},
        )
        self.assertRedirects(response_remember, reverse('dashboard'))
        self.assertFalse(self.client.session.get_expire_at_browser_close())

    def test_user_without_profile_can_render_navbar_and_create_profile(self):
        User.objects.create_user(username='staffonly', password='Password123!')
        self.client.login(username='staffonly', password='Password123!')
        resp = self.client.get(reverse('home'))
        self.assertEqual(resp.status_code, 200)

        with override_settings(MEDIA_ROOT=self.temp_media):
            profile_resp = self.client.post(
                reverse('profile'),
                {
                    'phone': '9876543210',
                    'graduation_year': 2026,
                    'college': 'UCE Nagercoil',
                    'course': 'B.E CSE',
                    'resume': SimpleUploadedFile('resume.pdf', b'%PDF-1.4 sample'),
                },
                follow=True,
            )
        self.assertEqual(profile_resp.status_code, 200)
        self.assertContains(profile_resp, 'Your profile has been updated successfully!')

    def test_aptitude_test_allows_retake_and_shows_accurate_wrong_count(self):
        user = User.objects.create_user(username='student2', password='Password123!')
        Profile.objects.create(user=user)
        self.client.login(username='student2', password='Password123!')

        detail_url = reverse('aptitude_test_detail', kwargs={'test_id': self.test_obj.id})

        # First attempt: 1 correct, 1 wrong
        get1 = self.client.get(detail_url)
        token1 = get1.context['submit_token']
        post1 = self.client.post(
            detail_url,
            {
                'submit_token': token1,
                f'question_{self.q1.id}': 'B',
                f'question_{self.q2.id}': 'A',
            },
            follow=True,
        )
        self.assertEqual(post1.status_code, 200)
        attempt1 = AptitudeAttempt.objects.filter(student=user).latest('id')
        self.assertEqual(attempt1.score, 1)
        self.assertEqual(attempt1.wrong_count, 1)
        self.assertContains(post1, '<h4>1</h4>')

        # Duplicate POST with stale token redirects to existing attempt instead of creating a duplicate
        dup_post = self.client.post(
            detail_url,
            {
                'submit_token': token1,
                f'question_{self.q1.id}': 'B',
                f'question_{self.q2.id}': 'B',
            },
        )
        self.assertRedirects(dup_post, reverse('aptitude_result', kwargs={'attempt_id': attempt1.id}))
        self.assertEqual(AptitudeAttempt.objects.filter(student=user).count(), 1)

        # Second attempt (fresh GET): 2 correct, 0 wrong
        get2 = self.client.get(detail_url)
        token2 = get2.context['submit_token']
        post2 = self.client.post(
            detail_url,
            {
                'submit_token': token2,
                f'question_{self.q1.id}': 'B',
                f'question_{self.q2.id}': 'B',
            },
            follow=True,
        )
        self.assertEqual(post2.status_code, 200)
        self.assertEqual(AptitudeAttempt.objects.filter(student=user).count(), 2)
        attempt2 = AptitudeAttempt.objects.filter(student=user).latest('id')
        self.assertEqual(attempt2.score, 2)
        self.assertEqual(attempt2.wrong_count, 0)


class Phase2UIPolishTests(TestCase):
    def setUp(self):
        self.temp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp_media, True)

    def test_company_logos_and_navigation_links_render_across_pages(self):
        with override_settings(MEDIA_ROOT=self.temp_media):
            # Minimal valid 1x1 PNG bytes
            png_bytes = (
                b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01'
                b'\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4'
                b'\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x03\x00\x08\xfc\x02\xfe'
                b'\xa7\x9a\xa0\xa0\x00\x00\x00\x00IEND\xaeB`\x82'
            )
            company = Company.objects.create(
                name='Zeta Labs',
                industry='PRODUCT',
                location='Chennai, India',
                is_featured=True,
                logo=SimpleUploadedFile('zeta.png', png_bytes, content_type='image/png'),
            )
            job = Job.objects.create(
                company=company,
                title='Backend Engineer',
                location='Chennai, India',
                job_type='FULL_TIME',
                experience='0-2 Yrs',
                salary_min=7,
                salary_max=11,
                skills='Python, Django',
                description='Develop scalable APIs.',
            )
            staff_user = User.objects.create_user(
                username='adminuser',
                password='Password123!',
                is_staff=True,
            )
            Profile.objects.create(user=staff_user)
            Application.objects.create(
                applicant=staff_user,
                job=job,
                full_name='Admin User',
                email='admin@example.com',
                phone='9876543210',
                resume=SimpleUploadedFile('cv.pdf', b'%PDF-1.4 cv'),
                status='INTERVIEW',
            )

            self.client.login(username='adminuser', password='Password123!')

            home_resp = self.client.get(reverse('home'))
            self.assertEqual(home_resp.status_code, 200)
            self.assertContains(home_resp, company.logo.url)
            self.assertContains(home_resp, reverse('company_detail', kwargs={'slug': company.slug}))
            self.assertContains(home_resp, reverse('apply_job', kwargs={'slug': job.slug}))
            self.assertContains(home_resp, reverse('admin_dashboard'))

            opp_resp = self.client.get(f"{reverse('opportunities')}?experience=0-2")
            self.assertEqual(opp_resp.status_code, 200)
            self.assertContains(opp_resp, company.logo.url)
            self.assertContains(opp_resp, 'value="0-2"')

            apply_resp = self.client.get(reverse('apply_job', kwargs={'slug': job.slug}))
            self.assertEqual(apply_resp.status_code, 200)
            self.assertContains(apply_resp, company.logo.url)

            dash_resp = self.client.get(reverse('dashboard'))
            self.assertEqual(dash_resp.status_code, 200)
            self.assertContains(dash_resp, company.logo.url)

            apps_resp = self.client.get(reverse('my_applications'))
            self.assertEqual(apps_resp.status_code, 200)
            self.assertContains(apps_resp, company.logo.url)
            self.assertContains(apps_resp, 'Interview Scheduled')

            admin_resp = self.client.get(reverse('admin_dashboard'))
            self.assertEqual(admin_resp.status_code, 200)
            self.assertContains(admin_resp, company.logo.url)


def _make_docx_bytes(paragraphs):
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_minimal_pdf_bytes(text_lines):
    """Build a minimal valid text-extractable PDF in memory."""
    stream_cmds = ['BT', '/F1 12 Tf', '50 750 Td']
    for idx, line in enumerate(text_lines):
        escaped = line.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
        if idx > 0:
            stream_cmds.append('0 -16 Td')
        stream_cmds.append(f'({escaped}) Tj')
    stream_cmds.append('ET')
    stream_bytes = '\n'.join(stream_cmds).encode('latin-1')

    objects = [
        b'1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n',
        b'2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n',
        b'3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n',
        f'4 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n'.encode('latin-1') + stream_bytes + b'\nendstream\nendobj\n',
        b'5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n',
    ]

    pdf = bytearray(b'%PDF-1.4\n')
    offsets = []
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode('latin-1'))
    for off in offsets:
        pdf.extend(f'{off:010d} 00000 n \n'.encode('latin-1'))
    pdf.extend(f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n'.encode('latin-1'))
    return bytes(pdf)


class Phase3ResumeAnalyzerTests(TestCase):
    def setUp(self):
        self.temp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp_media, True)

        self.company = Company.objects.create(
            name='NovaTech',
            industry='PRODUCT',
            location='Bangalore, India',
        )
        self.job = Job.objects.create(
            company=self.company,
            title='Python Django Developer',
            location='Bangalore, India',
            job_type='FULL_TIME',
            experience='0-2 Yrs',
            salary_min=8,
            salary_max=14,
            skills='Python, Django, SQL, Docker, REST API',
            description='Build REST APIs with Python, Django, SQL, and Docker. Strong communication and teamwork.',
        )
        self.student_a = User.objects.create_user(username='alice', password='Password123!')
        self.profile_a = Profile.objects.create(user=self.student_a)
        self.student_b = User.objects.create_user(username='bob', password='Password123!')
        self.profile_b = Profile.objects.create(user=self.student_b)

        self.sample_docx = _make_docx_bytes([
            'Alice Kumar | alice@example.com | +91 9876543210 | github.com/alice | linkedin.com/in/alice',
            'EDUCATION',
            'B.E. Computer Science, UCE Nagercoil (2026) - CGPA 8.9',
            'SKILLS',
            'Python, Django, SQL, Git, HTML, CSS, Communication, Teamwork, Problem Solving',
            'PROJECTS',
            'Built Placement Portal API using Django and SQLite, improved query latency by 35% for 500+ users.',
            'Designed automated test suite and led a team of 4 developers.',
            'EXPERIENCE',
            'Software Engineering Intern at NovaTech: implemented 10+ REST endpoints and reduced errors by 20%.',
        ])
        self.sample_pdf = _make_minimal_pdf_bytes([
            'Bob Tester | bob@example.com | +91 9123456789 | github.com/bob',
            'Education: B.Tech IT 2026',
            'Skills: Python, Django, SQL, Communication, Leadership',
            'Projects: Built web app and improved speed by 25% using Python and SQL.',
            'Experience: Interned at TechCorp developing REST API services.',
        ])

    def test_docx_analysis_local_fallback_when_no_api_key(self):
        with override_settings(GEMINI_API_KEY=''):
            result = analyze_resume(
                raw_bytes=self.sample_docx,
                filename='alice_resume.docx',
                target_job=self.job,
            )
        self.assertEqual(result.file_type, 'DOCX')
        self.assertGreaterEqual(result.ats_score, 65)
        self.assertLessEqual(result.ats_score, 100)
        self.assertEqual(sum(v['score'] for v in result.ats_breakdown.values()), result.ats_score)
        self.assertIn('Python', result.technical_skills)
        self.assertIn('Django', result.technical_skills)
        self.assertIn('Communication', result.soft_skills)
        self.assertIn('Python', result.matched_skills)
        self.assertIn('Docker', result.missing_skills)
        self.assertEqual(result.analysis_source, 'LOCAL')
        self.assertTrue(result.strengths)
        self.assertTrue(result.suggestions)

    def test_pdf_extraction_and_gemini_integration_plus_fallback(self):
        fake_response = MagicMock()
        fake_response.text = json.dumps({
            'summary': 'Strong backend candidate with solid Python and Django skills.',
            'strengths': ['Strong Python and Django backend experience', 'Clear quantified project impact'],
            'weaknesses': ['Docker containerization experience is not highlighted'],
            'suggestions': ['Add a Dockerized deployment project', 'Include GitHub repository links'],
            'additional_technical_skills': ['Pytest'],
            'additional_soft_skills': ['Adaptability'],
        })
        fake_client = MagicMock()
        fake_client.models.generate_content.return_value = fake_response

        with override_settings(GEMINI_API_KEY='secret-test-key-never-expose', GEMINI_MODEL='gemini-2.5-flash'):
            with patch('google.genai.Client', return_value=fake_client):
                res_ai = analyze_resume(
                    raw_bytes=self.sample_pdf,
                    filename='bob_resume.pdf',
                    target_job=self.job,
                )

        self.assertEqual(res_ai.file_type, 'PDF')
        self.assertEqual(res_ai.analysis_source, 'GEMINI')
        self.assertIn('Pytest', res_ai.technical_skills)
        self.assertIn('Adaptability', res_ai.soft_skills)
        self.assertEqual(res_ai.summary, 'Strong backend candidate with solid Python and Django skills.')

        # If Gemini raises an error, analyzer must fall back cleanly to LOCAL
        with override_settings(GEMINI_API_KEY='secret-test-key-never-expose'):
            with patch('google.genai.Client', side_effect=RuntimeError('API timeout')):
                res_fb = analyze_resume(
                    raw_bytes=self.sample_pdf,
                    filename='bob_resume.pdf',
                    target_job=self.job,
                )
        self.assertEqual(res_fb.analysis_source, 'LOCAL')
        self.assertIn('unavailable', res_fb.ai_status_note.lower())
        self.assertTrue(res_fb.suggestions)

    def test_file_validation_rejects_bad_extensions_signatures_and_oversized(self):
        with self.assertRaises(ResumeValidationError):
            analyze_resume(b'plain text', 'notes.txt')

        with self.assertRaises(ResumeValidationError):
            analyze_resume(b'not a real pdf', 'fake.pdf')

        with override_settings(RESUME_MAX_UPLOAD_MB=1):
            oversized = b'%PDF-1.4\n' + (b'A' * (1024 * 1024 + 50))
            with self.assertRaises(ResumeValidationError):
                analyze_resume(oversized, 'huge.pdf')

        empty_pdf = _make_minimal_pdf_bytes(['Hi'])
        with self.assertRaises(ResumeExtractionError):
            analyze_resume(empty_pdf, 'tiny.pdf')

    def test_views_require_auth_enforce_ownership_and_never_leak_api_key(self):
        # Unauthenticated redirects to login
        anon_resp = self.client.get(reverse('resume_analyzer'))
        self.assertEqual(anon_resp.status_code, 302)

        with override_settings(
            MEDIA_ROOT=self.temp_media,
            GEMINI_API_KEY='super-secret-gemini-key-xyz',
        ):
            self.client.login(username='alice', password='Password123!')

            # Upload & analyze via view (mocking Gemini failure -> graceful local fallback)
            with patch('google.genai.Client', side_effect=RuntimeError('network down')):
                post_resp = self.client.post(
                    reverse('resume_analyzer'),
                    {
                        'resume_file': SimpleUploadedFile(
                            'alice_cv.docx',
                            self.sample_docx,
                            content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                        ),
                        'target_job': self.job.id,
                        'target_role': 'Backend Developer',
                        'job_description': 'Python, Django, Docker',
                    },
                    follow=True,
                )
            self.assertEqual(post_resp.status_code, 200)
            self.assertNotContains(post_resp, 'super-secret-gemini-key-xyz')

            analysis = ResumeAnalysis.objects.get(student=self.student_a)
            self.assertEqual(analysis.file_type, 'DOCX')
            self.assertEqual(analysis.analysis_source, 'LOCAL')

            # Also verify analyzing using Profile.resume works
            self.profile_a.resume = SimpleUploadedFile('profile_cv.pdf', self.sample_pdf, content_type='application/pdf')
            self.profile_a.save()
            with patch('google.genai.Client', side_effect=RuntimeError('offline')):
                profile_post = self.client.post(
                    reverse('resume_analyzer'),
                    {'use_profile_resume': True},
                    follow=True,
                )
            self.assertEqual(profile_post.status_code, 200)
            self.assertEqual(ResumeAnalysis.objects.filter(student=self.student_a).count(), 2)

            # Student B cannot view or delete Student A's analysis
            self.client.logout()
            self.client.login(username='bob', password='Password123!')
            detail_url = reverse('resume_analysis_detail', kwargs={'analysis_id': analysis.id})
            delete_url = reverse('resume_analysis_delete', kwargs={'analysis_id': analysis.id})
            self.assertEqual(self.client.get(detail_url).status_code, 404)
            self.assertEqual(self.client.post(delete_url).status_code, 404)
            self.assertTrue(ResumeAnalysis.objects.filter(id=analysis.id).exists())

            # Student A can delete their own analysis
            self.client.logout()
            self.client.login(username='alice', password='Password123!')
            del_resp = self.client.post(delete_url, follow=True)
            self.assertEqual(del_resp.status_code, 200)
            self.assertFalse(ResumeAnalysis.objects.filter(id=analysis.id).exists())


class Phase4ResumeAnalyzerUITests(TestCase):
    def setUp(self):
        self.temp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp_media, True)

        self.company = Company.objects.create(
            name='CloudScale',
            industry='PRODUCT',
            location='Hyderabad, India',
        )
        self.job = Job.objects.create(
            company=self.company,
            title='Full Stack Engineer',
            location='Hyderabad, India',
            job_type='FULL_TIME',
            experience='0-2 Yrs',
            salary_min=9,
            salary_max=15,
            skills='Python, Django, React, SQL',
            description='Build full stack apps.',
        )
        self.user = User.objects.create_user(username='priya', password='Password123!')
        self.profile = Profile.objects.create(user=self.user)

    def test_resume_analyzer_ui_and_dashboard_profile_integration(self):
        with override_settings(MEDIA_ROOT=self.temp_media, GEMINI_API_KEY='secret-ui-key-123'):
            self.client.login(username='priya', password='Password123!')

            # Navbar, Dashboard, Profile, and Apply Job all integrate Resume Analyzer links
            dash_empty = self.client.get(reverse('dashboard'))
            self.assertEqual(dash_empty.status_code, 200)
            self.assertContains(dash_empty, reverse('resume_analyzer'))
            self.assertContains(dash_empty, 'Scan My Resume')

            profile_resp = self.client.get(reverse('profile'))
            self.assertEqual(profile_resp.status_code, 200)
            self.assertContains(profile_resp, reverse('resume_analyzer'))

            apply_resp = self.client.get(reverse('apply_job', kwargs={'slug': self.job.slug}))
            self.assertEqual(apply_resp.status_code, 200)
            self.assertContains(apply_resp, f"{reverse('resume_analyzer')}?job={self.job.id}")

            # Analyzer upload page renders dropzone, progress panel, and modal
            analyzer_get = self.client.get(f"{reverse('resume_analyzer')}?job={self.job.id}")
            self.assertEqual(analyzer_get.status_code, 200)
            self.assertContains(analyzer_get, 'id="resumeDropzone"')
            self.assertContains(analyzer_get, 'id="analyzerLoadingPanel"')
            self.assertContains(analyzer_get, 'id="deleteAnalysisModal"')
            self.assertNotContains(analyzer_get, 'secret-ui-key-123')

            # Submit resume and check Gemini AI result rendering + Dashboard widget update
            docx_bytes = _make_docx_bytes([
                'Priya S | priya@example.com | +91 9876543210 | github.com/priya',
                'EDUCATION',
                'B.E CSE 2026',
                'SKILLS',
                'Python, Django, SQL, Communication, Teamwork',
                'PROJECTS',
                'Built e-commerce site with Django and SQL, improved load time by 40%.',
                'EXPERIENCE',
                'Web Developer Intern.',
            ])
            fake_response = MagicMock()
            fake_response.text = json.dumps({
                'summary': 'Strong Django developer ready for Full Stack roles.',
                'strengths': ['Solid Python and Django foundation'],
                'weaknesses': ['React experience not demonstrated'],
                'suggestions': ['Build a React frontend project integrated with Django'],
                'additional_technical_skills': [],
                'additional_soft_skills': [],
            })
            fake_client = MagicMock()
            fake_client.models.generate_content.return_value = fake_response

            with patch('google.genai.Client', return_value=fake_client):
                detail_resp = self.client.post(
                    reverse('resume_analyzer'),
                    {
                        'resume_file': SimpleUploadedFile(
                            'priya_cv.docx',
                            docx_bytes,
                            content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                        ),
                        'target_job': self.job.id,
                    },
                    follow=True,
                )

            self.assertEqual(detail_resp.status_code, 200)
            self.assertContains(detail_resp, 'Google Gemini AI')
            self.assertContains(detail_resp, 'ATS Scoring Breakdown')
            self.assertContains(detail_resp, 'React')
            self.assertContains(detail_resp, 'Solid Python and Django foundation')
            self.assertContains(detail_resp, 'id="deleteAnalysisModal"')
            self.assertNotContains(detail_resp, 'secret-ui-key-123')

            dash_after = self.client.get(reverse('dashboard'))
            self.assertEqual(dash_after.status_code, 200)
            self.assertContains(dash_after, 'priya_cv.docx')
            self.assertContains(dash_after, 'View Full Report')


class Phase5EndToEndAuditTests(TestCase):
    def setUp(self):
        self.temp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp_media, True)

        self.company = Company.objects.create(
            name='Apex Systems',
            industry='IT',
            location='Pune, India',
            is_featured=True,
        )
        self.job = Job.objects.create(
            company=self.company,
            title='Cloud Engineer',
            location='Pune, India',
            job_type='FULL_TIME',
            experience='0-2 Yrs',
            salary_min=6,
            salary_max=10,
            skills='AWS, Linux, Python',
            description='Manage cloud workloads.',
        )
        self.announcement = Announcement.objects.create(
            title='Campus Placement Drive',
            description='Register before Friday.',
            is_important=True,
        )

    def test_end_to_end_registration_logout_contact_and_job_application(self):
        # 1. Registration creates user + profile and redirects to dashboard
        reg_resp = self.client.post(
            reverse('register'),
            {
                'first_name': 'Kiran',
                'last_name': 'Rao',
                'username': 'kiranrao',
                'email': 'kiran@example.com',
                'password1': 'StrongPass987!',
                'password2': 'StrongPass987!',
            },
        )
        self.assertRedirects(reg_resp, reverse('dashboard'))
        user = User.objects.get(username='kiranrao')
        self.assertTrue(Profile.objects.filter(user=user).exists())

        # 2. Normal student cannot access admin_dashboard
        self.assertEqual(self.client.get(reverse('admin_dashboard')).status_code, 302)

        # 3. Companies & opportunities filtering
        comp_resp = self.client.get(f"{reverse('companies')}?q=Apex&industry=IT")
        self.assertEqual(comp_resp.status_code, 200)
        self.assertContains(comp_resp, 'Apex Systems')

        opp_resp = self.client.get(f"{reverse('opportunities')}?q=Cloud&location=Pune&job_type=FULL_TIME&experience=0-2")
        self.assertEqual(opp_resp.status_code, 200)
        self.assertContains(opp_resp, 'Cloud Engineer')

        # 4. Job application + duplicate guard + dashboard & my_applications reflection
        with override_settings(MEDIA_ROOT=self.temp_media):
            apply_url = reverse('apply_job', kwargs={'slug': self.job.slug})
            app_resp = self.client.post(
                apply_url,
                {
                    'full_name': 'Kiran Rao',
                    'email': 'kiran@example.com',
                    'phone': '9876543210',
                    'resume': SimpleUploadedFile('kiran_cv.pdf', b'%PDF-1.4 kiran resume'),
                    'cover_letter': 'Excited to apply.',
                },
                follow=True,
            )
            self.assertEqual(app_resp.status_code, 200)
            self.assertContains(app_resp, 'Application Already Submitted!')
            self.assertEqual(Application.objects.filter(applicant=user, job=self.job).count(), 1)

        my_apps = self.client.get(reverse('my_applications'))
        self.assertEqual(my_apps.status_code, 200)
        self.assertContains(my_apps, 'Cloud Engineer')

        dash_resp = self.client.get(reverse('dashboard'))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertContains(dash_resp, 'Cloud Engineer')

        # 5. Announcements & Contact submission
        ann_resp = self.client.get(reverse('announcements'))
        self.assertEqual(ann_resp.status_code, 200)
        self.assertContains(ann_resp, 'Campus Placement Drive')

        contact_resp = self.client.post(
            reverse('contact'),
            {
                'name': 'Kiran Rao',
                'email': 'kiran@example.com',
                'subject': 'Placement Query',
                'message': 'When is the interview schedule?',
            },
            follow=True,
        )
        self.assertEqual(contact_resp.status_code, 200)
        self.assertTrue(ContactMessage.objects.filter(subject='Placement Query').exists())

        # 6. Logout redirects home and clears session
        logout_resp = self.client.get(reverse('logout'))
        self.assertRedirects(logout_resp, reverse('home'))
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 302)

        # 7. Custom 404 page
        not_found = self.client.get('/this-route-does-not-exist-404/')
        self.assertEqual(not_found.status_code, 404)

    def test_raw_resume_text_and_api_key_not_exposed_in_detail_view(self):
        user = User.objects.create_user(username='secuser', password='Password123!')
        Profile.objects.create(user=user)
        unique_secret_line = 'PRIVATE_EXTRACTED_MARKER_991122'
        analysis = ResumeAnalysis.objects.create(
            student=user,
            original_filename='sec.pdf',
            file_type='PDF',
            extracted_text=unique_secret_line,
            word_count=200,
            ats_score=75,
            job_match_score=70,
            ats_breakdown={},
            technical_skills=['Python'],
            soft_skills=['Communication'],
            matched_skills=['Python'],
            missing_skills=[],
            strengths=['Good skills'],
            weaknesses=[],
            suggestions=['Add projects'],
            summary='Summary text.',
            analysis_source='LOCAL',
            ai_status_note='Local analysis.',
        )
        with override_settings(GEMINI_API_KEY='DO_NOT_LEAK_KEY_000'):
            self.client.login(username='secuser', password='Password123!')
            resp = self.client.get(reverse('resume_analysis_detail', kwargs={'analysis_id': analysis.id}))
            self.assertEqual(resp.status_code, 200)
            self.assertNotContains(resp, 'DO_NOT_LEAK_KEY_000')
            self.assertNotContains(resp, unique_secret_line)
