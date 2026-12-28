import json
import os
import re
import secrets
import struct
import subprocess
import sys
from datetime import date
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from accounts.models import Book


def assert_only_college_logo_images(test_case, response):
    image_tags = re.findall(rb'<img\b[^>]*>', response.content)
    test_case.assertTrue(image_tags)
    for image_tag in image_tags:
        test_case.assertIn(b'cec-logo-image', image_tag)
        test_case.assertIn(b'accounts/images/cebu-eastern-college-logo.png', image_tag)


class SecuritySettingsTests(SimpleTestCase):
    environment_variables = (
        'DJANGO_SECRET_KEY',
        'DJANGO_DEBUG',
        'DJANGO_ALLOWED_HOSTS',
        'DJANGO_SECURE_SSL_REDIRECT',
        'DJANGO_SESSION_COOKIE_SECURE',
        'DJANGO_CSRF_COOKIE_SECURE',
        'DJANGO_SECURE_HSTS_SECONDS',
        'DJANGO_EMAIL_HOST',
        'DJANGO_EMAIL_PORT',
        'DJANGO_EMAIL_USERNAME',
        'DJANGO_EMAIL_PASSWORD',
        'DJANGO_EMAIL_USE_TLS',
    )
    settings_script = """
import json
from config import settings

print(json.dumps({
    'DEBUG': settings.DEBUG,
    'ALLOWED_HOSTS': settings.ALLOWED_HOSTS,
    'SECURE_SSL_REDIRECT': settings.SECURE_SSL_REDIRECT,
    'SESSION_COOKIE_SECURE': settings.SESSION_COOKIE_SECURE,
    'CSRF_COOKIE_SECURE': settings.CSRF_COOKIE_SECURE,
    'SECURE_HSTS_SECONDS': settings.SECURE_HSTS_SECONDS,
    'SECURE_HSTS_INCLUDE_SUBDOMAINS': settings.SECURE_HSTS_INCLUDE_SUBDOMAINS,
    'SECURE_HSTS_PRELOAD': settings.SECURE_HSTS_PRELOAD,
    'MAILER_BACKEND': settings.MAILERS['default']['BACKEND'],
    'MAILER_HOST': settings.MAILERS['default'].get('OPTIONS', {}).get('host'),
    'MAILER_PORT': settings.MAILERS['default'].get('OPTIONS', {}).get('port'),
    'MAILER_USE_TLS': settings.MAILERS['default'].get('OPTIONS', {}).get('use_tls'),
}))
"""

    def run_settings_process(self, settings_environment):
        environment = os.environ.copy()
        for name in self.environment_variables:
            environment.pop(name, None)
        environment.update(settings_environment)

        return subprocess.run(
            [sys.executable, '-c', self.settings_script],
            cwd=Path(__file__).resolve().parents[1],
            env=environment,
            capture_output=True,
            text=True,
        )

    def test_secret_key_is_required(self):
        result = self.run_settings_process({})

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("KeyError: 'DJANGO_SECRET_KEY'", result.stderr)

    def test_production_email_host_is_required(self):
        result = self.run_settings_process({
            'DJANGO_SECRET_KEY': secrets.token_urlsafe(32),
        })

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("KeyError: 'DJANGO_EMAIL_HOST'", result.stderr)

    def test_production_defaults_and_allowed_hosts(self):
        result = self.run_settings_process({
            'DJANGO_SECRET_KEY': secrets.token_urlsafe(32),
            'DJANGO_ALLOWED_HOSTS': 'library.example.com, books.example.com',
            'DJANGO_EMAIL_HOST': 'smtp.example.com',
        })

        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads(result.stdout)
        self.assertFalse(settings['DEBUG'])
        self.assertEqual(
            settings['ALLOWED_HOSTS'],
            ['library.example.com', 'books.example.com'],
        )
        self.assertTrue(settings['SECURE_SSL_REDIRECT'])
        self.assertTrue(settings['SESSION_COOKIE_SECURE'])
        self.assertTrue(settings['CSRF_COOKIE_SECURE'])
        self.assertEqual(settings['SECURE_HSTS_SECONDS'], 31536000)
        self.assertTrue(settings['SECURE_HSTS_INCLUDE_SUBDOMAINS'])
        self.assertTrue(settings['SECURE_HSTS_PRELOAD'])
        self.assertEqual(
            settings['MAILER_BACKEND'],
            'django.core.mail.backends.smtp.EmailBackend',
        )
        self.assertEqual(settings['MAILER_HOST'], 'smtp.example.com')
        self.assertEqual(settings['MAILER_PORT'], 587)
        self.assertTrue(settings['MAILER_USE_TLS'])

    def test_development_defaults_disable_production_only_security_flags(self):
        result = self.run_settings_process({
            'DJANGO_SECRET_KEY': secrets.token_urlsafe(32),
            'DJANGO_DEBUG': 'true',
        })

        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads(result.stdout)
        self.assertTrue(settings['DEBUG'])
        self.assertEqual(
            settings['ALLOWED_HOSTS'],
            ['localhost', '127.0.0.1', 'testserver'],
        )
        self.assertFalse(settings['SECURE_SSL_REDIRECT'])
        self.assertFalse(settings['SESSION_COOKIE_SECURE'])
        self.assertFalse(settings['CSRF_COOKIE_SECURE'])
        self.assertEqual(settings['SECURE_HSTS_SECONDS'], 0)
        self.assertEqual(
            settings['MAILER_BACKEND'],
            'django.core.mail.backends.console.EmailBackend',
        )


class LibraryPageTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.student = user_model.objects.create_user(
            username='student',
            password='student-pass-123',
        )
        self.staff = user_model.objects.create_user(
            username='librarian',
            password='staff-pass-123',
            is_staff=True,
            is_superuser=True,
        )
        self.teacher = user_model.objects.create_user(
            username='teacher',
            password='teacher-pass-123',
            is_staff=True,
        )
        Book.objects.create(
            title='The Blue Orchard',
            author='A. Reader',
            category='Fiction',
            is_available=True,
        )
        Book.objects.create(
            title='Garden Science',
            author='B. Scholar',
            category='Science',
            is_available=False,
        )

    def test_college_logo_is_transparent_png_at_original_dimensions(self):
        logo_path = Path(__file__).resolve().parent / 'static' / 'accounts' / 'images' / 'cebu-eastern-college-logo.png'
        with logo_path.open('rb') as logo_file:
            header = logo_file.read(26)

        self.assertEqual(header[:8], b'\x89PNG\r\n\x1a\n')
        width, height, bit_depth, color_type = struct.unpack('>IIBB', header[16:26])
        self.assertEqual((width, height), (960, 875))
        self.assertEqual(bit_depth, 8)
        self.assertEqual(color_type, 6)

    def test_landing_and_portal_demo_are_available(self):
        landing = self.client.get(reverse('landing'))
        login_choice = self.client.get(reverse('login'))

        self.assertEqual(landing.status_code, 200)
        self.assertContains(landing, 'Welcome to the')
        self.assertContains(landing, 'class="hero-placeholder"')
        self.assertContains(landing, 'Your Gateway to Knowledge, Culture, and Discovery')
        self.assertContains(landing, 'Search books, articles, e-resources...')
        self.assertContains(landing, '/static/accounts/css/library-portal.css')
        self.assertNotContains(landing, '<style>')
        self.assertContains(landing, '<script>')
        self.assertNotContains(landing, '/static/accounts/css/shared.css')
        assert_only_college_logo_images(self, landing)
        self.assertEqual(landing.content.count(b'class="book-card"'), 5)
        self.assertContains(landing, 'href="' + reverse('login') + '"')
        self.assertContains(landing, 'Portal Login')
        self.assertContains(landing, 'Student &amp; Admin Login')
        self.assertContains(landing, 'class="logo-placeholder cec-logo-image"')
        self.assertContains(landing, 'class="hero-placeholder"')
        self.assertContains(landing, 'Upcoming Events')
        self.assertContains(landing, 'id="todayHours"')
        self.assertContains(landing, 'Monday – Friday')
        self.assertContains(landing, 'Contact Library Desk')
        self.assertContains(landing, 'Ask Library Admin')
        self.assertNotContains(landing, 'Ask a Librarian')
        self.assertContains(landing, '© Cebu Eastern College Library. All Rights Reserved.')
        self.assertContains(landing, 'aria-label="Facebook"')
        self.assertContains(landing, 'aria-label="Instagram"')
        self.assertContains(landing, 'aria-label="YouTube"')
        self.assertEqual(login_choice.status_code, 200)
        self.assertContains(login_choice, 'STUDENT LOGIN')
        self.assertContains(login_choice, 'CEBU EASTERN COLLEGE')
        self.assertContains(login_choice, 'Forgot Password?')
        self.assertContains(login_choice, 'Catalog')

        self.assertContains(login_choice, 'E-Resources')
        self.assertContains(login_choice, 'Help')
        self.assertContains(login_choice, 'data-login-role="student"')
        self.assertContains(login_choice, 'data-login-role="admin"')
        self.assertNotContains(login_choice, 'data-login-role="teacher"')
        self.assertContains(login_choice, 'Admin ID or Institutional Email')
        self.assertContains(login_choice, 'Student ID or Institutional Email')
        self.assertContains(login_choice, 'Need an account? Contact the Library Admin.')
        self.assertContains(login_choice, '2023-01452 or student@cebueasterncollege.edu.ph')
        self.assertNotContains(login_choice, 'Student123')
        self.assertNotContains(login_choice, 'Admin123')
        self.assertContains(login_choice, '© Cebu Eastern College Library. All Rights Reserved. | Leon Kilat St., Cebu City, Philippines')
        self.assertNotContains(login_choice, 'studentacc123')
        self.assertNotContains(login_choice, 'teacheracc123')
        self.assertNotContains(login_choice, 'adminacc123')
        self.assertNotContains(login_choice, 'Student456!')
        self.assertContains(login_choice, 'Incorrect ID or password.')
        self.assertContains(login_choice, 'This field is required.')
        self.assertContains(login_choice, 'Access your CEC Library account')
        self.assertContains(login_choice, 'id="rememberDevice" name="remember" type="checkbox"')
        self.assertContains(login_choice, 'Remember device')
        self.assertContains(login_choice, 'id="accountCreationForm"')
        self.assertContains(login_choice, 'id="firstLoginForm"')
        self.assertNotContains(login_choice, '/static/accounts/css/shared.css')
        self.assertContains(login_choice, '/static/accounts/css/library-portal.css')
        self.assertNotContains(login_choice, '<style>')
        self.assertContains(login_choice, '<script>')
        self.assertNotContains(login_choice, 'href="/register/"')
        self.assertContains(login_choice, 'class="logo-placeholder cec-logo-image"')
        self.assertContains(login_choice, 'class="card-logo-placeholder cec-logo-image"')
        assert_only_college_logo_images(self, login_choice)
        self.assertContains(login_choice, '<form')

        response = self.client.post(
            reverse('login'),
            {'username': 'student', 'password': 'student-pass-123'},
        )
        self.assertEqual(response.status_code, 405)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_landing_catalog_save_buttons_are_student_scoped(self):
        landing = self.client.get(reverse('landing'))
        self.assertNotContains(landing, 'class="save-book-button" data-save-book type="button"')

        self.client.post(
            reverse('login_authenticate'),
            {
                'identifier': '2022-0481',
                'password': 'Student123',
                'role': 'student',
            },
        )
        landing = self.client.get(reverse('landing'))
        self.assertContains(landing, 'class="save-book-button" data-save-book type="button', count=3)
        self.assertContains(landing, '"2022-0481"')

    def test_landing_page_has_requested_navigation_sections(self):
        landing = self.client.get(reverse('landing'))

        self.assertEqual(landing.status_code, 200)
        for section_id in (
            'home',
            'featured',
            'catalog',
            'digital-resources',
            'research-guides',
            'services',
            'about',
            'contact',
        ):
            self.assertContains(landing, f'id="{section_id}"')

        for content in (
            'Start your research with confidence.',
            'Narrow a broad idea into a clear research question.',
            'Search books, journals, and theses in the library.',
            'Check the author, date, and accuracy of a source.',
            'Learn APA and MLA basics and avoid plagiarism.',
            'Support for every learner and teacher at Cebu Eastern College.',
            'Borrow, return, and renew library materials.',
            'Ask a librarian for help with research.',
            'Book a quiet or group study space.',
            'Use workstations for academic work.',
            'Request copies of school documents.',
            'Leon Kilat St., Cebu City, Philippines',
        ):
            self.assertContains(landing, content)

    def test_registration_route_opens_account_management_access_check(self):
        response = self.client.get(reverse('register'))

        self.assertRedirects(
            response,
            reverse('login'),
            fetch_redirect_response=False,
        )

        response = self.client.post(
            reverse('register'),
            {'full_name': 'Demo Student', 'password': 'demo-password'},
        )
        self.assertEqual(response.status_code, 405)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(get_user_model().objects.count(), 3)

    def test_student_login_is_demo_only(self):
        login_page = self.client.get(reverse('student_login'))
        self.assertContains(login_page, 'Student Login')
        portal_stylesheet = b'/static/accounts/css/library-portal.css'
        student_stylesheet = b'/static/accounts/css/student.css'
        self.assertIn(portal_stylesheet, login_page.content)
        self.assertIn(student_stylesheet, login_page.content)
        self.assertLess(
            login_page.content.index(portal_stylesheet),
            login_page.content.index(student_stylesheet),
        )
        self.assertContains(login_page, 'class="library-placeholder"')
        self.assertContains(login_page, 'id="rememberMe" name="remember" type="checkbox"')
        self.assertContains(login_page, reverse('login_authenticate'))
        self.assertNotContains(login_page, 'Student123')
        self.assertNotContains(login_page, 'Student456!')
        self.assertContains(login_page, 'Remember device')
        self.assertContains(login_page, 'Incorrect ID or password.')
        self.assertContains(login_page, 'This field is required.')
        self.assertNotContains(login_page, 'class="google-button"')
        self.assertNotContains(login_page, 'class="divider"')
        assert_only_college_logo_images(self, login_page)

        response = self.client.post(
            reverse('student_login'),
            {'username': 'student', 'password': 'student-pass-123'},
        )
        self.assertEqual(response.status_code, 405)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_demo_login_routes_by_role_and_rejects_invalid_credentials(self):
        response = self.client.post(
            reverse('login_authenticate'),
            {'identifier': '2022-0481', 'password': 'wrong', 'role': 'student'},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()['message'], 'Incorrect ID or password.')

        response = self.client.post(
            reverse('login_authenticate'),
            {'identifier': '2022-0481', 'password': 'Student123', 'role': 'student'},
        )
        self.assertEqual(response.json()['redirect_url'], reverse('home'))
        self.assertEqual(self.client.get(reverse('admin_home')).url, reverse('home'))

        response = self.client.post(reverse('logout'))
        self.assertRedirects(response, reverse('login'), fetch_redirect_response=False)
        response = self.client.post(
            reverse('login_authenticate'),
            {'identifier': 'EMP-2024-0082', 'password': 'Admin123', 'role': 'admin'},
        )
        self.assertEqual(response.json()['redirect_url'], reverse('admin_home'))
        self.assertEqual(self.client.get(reverse('admin_home')).status_code, 200)
        self.assertEqual(self.client.get(reverse('home')).url, reverse('admin_home'))

    def test_student_profile_is_role_protected_and_contains_requested_sections(self):
        self.assertRedirects(
            self.client.get(reverse('student_profile')),
            reverse('login'),
            fetch_redirect_response=False,
        )

        self.client.post(
            reverse('login_authenticate'),
            {'identifier': '2022-0481', 'password': 'Student123', 'role': 'student'},
        )
        dashboard = self.client.get(reverse('home'))
        self.assertContains(dashboard, 'Edit Profile')
        self.assertContains(dashboard, f'href="{reverse("student_profile")}?edit=1"')
        self.assertContains(dashboard, 'id="libraryPassButton"')
        self.assertContains(dashboard, 'id="libraryPassModal"')
        self.assertContains(dashboard, 'Download Pass')

        response = self.client.get(reverse('student_profile'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '/static/accounts/css/student.css')
        self.assertNotContains(response, '<style>')
        for content in (
            'Kyle Santos',
            '2022-0481',
            'Personal &amp; Academic Information',
            'Active Borrowed Books &amp; Activity Summary',
            'Account &amp; Security Settings',
            'Recent Reading Activity',
            'View Digital QR Pass',
            'Kyle S. Santos',
            'LIBRARY PASS',
            'Member Since',
            'Oct 2027',
            'Present this pass at the Library Desk.',
            'Download Pass',
            'Full Screen',
            'id="libraryPassModal"',
            'id="editProfilePicture"',
            'Edit Profile Picture',
            'id="profilePictureModal"',
            'Take Photo',
            'Upload Picture',
            'Yes, Use Photo',
            'Try Again',
            'To correct your school information, please visit the Library Admin.',
            'Institutional Email',
            'Change Password',
            'Save Changes',
            'id="currentPassword"',
        ):
            self.assertContains(response, content)
        assert_only_college_logo_images(self, response)

        class AfterPassExpiry(date):
            @classmethod
            def today(cls):
                return cls(2027, 11, 1)

        with patch('accounts.views.date', AfterPassExpiry):
            expired_response = self.client.get(reverse('student_profile'))
        self.assertContains(expired_response, 'Expired')
        self.assertContains(expired_response, 'Please visit the Library Desk.')

        self.client.post(reverse('logout'))
        self.client.post(
            reverse('login_authenticate'),
            {'identifier': 'EMP-2024-0082', 'password': 'Admin123', 'role': 'admin'},
        )
        self.assertRedirects(
            self.client.get(reverse('student_profile')),
            reverse('admin_home'),
            fetch_redirect_response=False,
        )

    def test_registration_endpoints_are_admin_only(self):
        self.assertRedirects(
            self.client.get(reverse('register_student')),
            reverse('login'),
            fetch_redirect_response=False,
        )
        self.assertRedirects(
            self.client.get(reverse('register_admin')),
            reverse('login'),
            fetch_redirect_response=False,
        )
        response = self.client.post(reverse('create_library_account'), {})
        self.assertEqual(response.status_code, 403)

        self.client.post(
            reverse('login_authenticate'),
            {'identifier': '2022-0481', 'password': 'Student123', 'role': 'student'},
        )
        self.assertEqual(
            self.client.post(reverse('create_library_account'), {}).status_code,
            403,
        )
        self.assertRedirects(
            self.client.get(reverse('register_admin')),
            reverse('login'),
            fetch_redirect_response=False,
        )

    def test_coming_soon_routes_require_the_matching_role(self):
        response = self.client.get(reverse('coming_soon', args=['catalog']))
        self.assertRedirects(response, reverse('login'), fetch_redirect_response=False)

        self.client.post(
            reverse('login_authenticate'),
            {'identifier': '2022-0481', 'password': 'Student123', 'role': 'student'},
        )
        response = self.client.get(reverse('coming_soon', args=['renewal']))
        self.assertContains(response, 'Book Renewal Coming Soon')
        self.assertContains(response, f'href="{reverse("home")}"')
        response = self.client.get(reverse('coming_soon', args=['librarian-help']))
        self.assertContains(response, 'Ask Library Admin Coming Soon')
        self.assertNotContains(response, 'Ask a Librarian')
        self.assertRedirects(
            self.client.get(reverse('coming_soon', args=['catalog'])),
            reverse('home'),
            fetch_redirect_response=False,
        )

        self.client.post(reverse('logout'))
        self.client.post(
            reverse('login_authenticate'),
            {'identifier': 'EMP-2024-0082', 'password': 'Admin123', 'role': 'admin'},
        )
        response = self.client.get(reverse('coming_soon', args=['catalog']))
        self.assertContains(response, 'Catalog Management Coming Soon')
        self.assertContains(response, f'href="{reverse("admin_home")}"')
        self.assertRedirects(
            self.client.get(reverse('coming_soon', args=['renewal'])),
            reverse('admin_home'),
            fetch_redirect_response=False,
        )

    def test_admin_registers_student_and_admin_accounts(self):
        self.client.post(
            reverse('login_authenticate'),
            {'identifier': 'EMP-2024-0082', 'password': 'Admin123', 'role': 'admin'},
        )
        student_registration = self.client.get(reverse('register_student'))
        self.assertContains(student_registration, 'Register Student Account')
        self.assertContains(student_registration, 'Admin Account')
        self.assertContains(student_registration, 'Switch to Student Registration')
        self.assertContains(student_registration, 'Back to Dashboard')

        response = self.client.post(
            reverse('create_library_account'),
            {
                'fullName': 'Sample Student',
                'schoolId': '2026-0100',
                'email': 'sample.student@cebueasterncollege.edu.ph',
                'role': 'student',
                'course': 'BS Information Technology',
                'yearLevel': 'First Year',
                'temporaryPassword': 'TempPass123!',
                'schoolIdChecked': 'on',
            },
        )
        self.assertEqual(response.status_code, 201)
        student = get_user_model().objects.get(username='2026-0100')
        self.assertTrue(student.check_password('TempPass123!'))
        self.assertTrue(student.library_account.must_change_password)
        self.assertFalse(student.is_staff)

        self.client.post(reverse('logout'))
        response = self.client.post(
            reverse('login_authenticate'),
            {
                'identifier': '2026-0100',
                'password': 'TempPass123!',
                'role': 'student',
            },
        )
        self.assertTrue(response.json()['must_change_password'])
        self.assertEqual(
            response.json()['redirect_url'],
            f"{reverse('login')}#change-password",
        )
        self.assertEqual(
            self.client.get(reverse('home')).url,
            f"{reverse('login')}#change-password",
        )

        response = self.client.post(
            reverse('change_library_password'),
            {
                'currentTemporaryPassword': 'TempPass123!',
                'newPassword': 'NewPass123!',
                'confirmPassword': 'NewPass123!',
            },
        )
        self.assertEqual(response.json()['redirect_url'], reverse('home'))
        student.refresh_from_db()
        self.assertTrue(student.check_password('NewPass123!'))
        self.assertFalse(student.library_account.must_change_password)
        self.assertContains(self.client.get(reverse('home')), 'Sample Student')

        self.client.post(reverse('logout'))
        admin_registration = self.client.post(
            reverse('login_authenticate'),
            {'identifier': 'EMP-2024-0082', 'password': 'Admin123', 'role': 'admin'},
        )
        self.assertEqual(admin_registration.status_code, 200)
        self.assertContains(self.client.get(reverse('register_admin')), 'Register Admin Account')
        response = self.client.post(
            reverse('create_library_account'),
            {
                'fullName': 'Backup Admin',
                'schoolId': 'EMP-2026-0001',
                'email': 'backup.admin@cebueasterncollege.edu.ph',
                'role': 'admin',
                'temporaryPassword': 'AdminTemp123!',
                'schoolIdChecked': 'on',
            },
        )
        self.assertEqual(response.status_code, 201)
        admin = get_user_model().objects.get(username='EMP-2026-0001')
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.check_password('AdminTemp123!'))

    def test_student_account_cannot_use_staff_login_or_dashboard(self):
        response = self.client.post(
            reverse('admin_login'),
            {'username': 'student', 'password': 'student-pass-123'},
        )
        self.assertContains(response, 'This account does not have administrator access.')

        response = self.client.get(reverse('admin_home'))
        self.assertRedirects(
            response,
            reverse('login'),
            fetch_redirect_response=False,
        )

    def test_non_admin_staff_cannot_login_to_admin_dashboard(self):
        response = self.client.post(
            reverse('admin_login'),
            {'username': 'teacher', 'password': 'teacher-pass-123'},
        )

        self.assertContains(response, 'This account does not have administrator access.')
        self.assertNotIn('_auth_user_id', self.client.session)

        self.client.force_login(self.teacher)
        response = self.client.get(reverse('admin_home'))
        self.assertRedirects(
            response,
            reverse('login'),
            fetch_redirect_response=False,
        )

    def test_admin_login_and_dashboard_renders_requested_data(self):
        admin_login_page = self.client.get(reverse('admin_login'))
        self.assertContains(admin_login_page, '/static/accounts/css/library-portal.css')
        self.assertContains(admin_login_page, '/static/accounts/css/admin.css')
        self.assertNotContains(admin_login_page, '<style>')

        response = self.client.post(
            reverse('admin_login'),
            {'username': 'librarian', 'password': 'staff-pass-123'},
        )

        self.assertRedirects(response, reverse('admin_home'))
        response = self.client.get(reverse('admin_home'))
        self.assertContains(response, 'Welcome back, Library Admin')
        self.assertContains(response, 'Cebu Eastern College Library')
        self.assertContains(response, 'Administrative Control Panel')
        self.assertContains(response, '42,850')
        self.assertContains(response, 'id="availableBooksCount">38,210</span> Available')
        self.assertContains(response, '4,640 On Loan')
        self.assertContains(response, '+142 this month')
        self.assertContains(response, 'ACTIVE LOANS')
        self.assertContains(response, 'OVERDUE RETURNS')
        self.assertContains(response, 'PENDING RESERVATIONS')
        self.assertContains(response, f'href="{reverse("admin_transactions")}"')
        self.assertContains(response, 'id="activityTransactionCount"')
        self.assertContains(response, 'CecLibraryTransactions')
        self.assertContains(response, 'Mark Joshua Santos')
        self.assertContains(response, 'Sofia Marie Lim')
        self.assertContains(response, 'David Reyes')
        self.assertContains(response, 'Angela Cruz')
        self.assertContains(response, 'All')
        self.assertContains(response, 'ISBN')
        self.assertContains(response, 'Account Management')
        self.assertContains(response, '/static/accounts/css/admin.css')
        self.assertNotContains(response, '<style>')
        self.assertContains(response, 'Reports')
        self.assertContains(response, 'Add Student Account')
        self.assertContains(response, 'Add New Book')
        self.assertContains(response, 'Issue / Return Book')
        for content in (
            'id="circulationModal"',
            'Issue Book',
            'Return Book',
            'Search student by ID or name',
            'Search book by title, ISBN, or accession number',
            'Confirm Issue',
            'Search by student ID or accession number',
            'Book condition',
            'Overdue fine:',
            'Confirm Return',
            '₱5 per day',
            'A production server must authorize every circulation action',
            'id="addBookModal"',
            'id="newBookTitle"',
            'id="newBookAuthor"',
            'ISBN (10 or 13 digits)',
            'id="newBookAccession"',
            'Filipiniana',
            'Publisher',
            'Year Published',
            'Number of Copies',
            'Shelf Location',
            'Description',
            'Blank book cover placeholder',
            'Save Book',
            'Save and Add Another',
            'Book added successfully.',
            'Optional JPG or PNG, up to 5 MB',
            'Production must enforce the admin role and save the book',
            'id="totalBooksCount"',
            'id="adminReservationsPanel"',
            'id="adminReservationsRows"',
            'id="pendingReservationCount">4</strong>',
            'id="pendingReservationAlertCount">4</span>',
            'id="pendingReservationAlertText">4 approvals to review</span>',
            'Search reservations by student name, student ID, book title, or room...',
            'Reference No.',
            'Student (name and ID)',
            'data-reservation-filter="Pending"',
            'data-reservation-filter="Approved"',
            'data-reservation-filter="Study Room"',
            'data-reservation-filter="Book Hold"',
            'reservation-status-pending',
            'reservation-status-approved',
            'reservation-status-declined',
            'reservation-status-completed',
            'reservation-status-cancelled',
            'id="reservationDialogModal"',
            'Reason for declining',
            'No reservations found',
            'A production server must authorize the admin, re-check conflicts and book stock',
            'cec-library-admin-reservations',
            'id="adminNotifications"',
            'id="adminNotificationPanel"',
            'id="adminNotificationBadge"',
            'id="adminMarkAllRead"',
            'No new notifications',
            'id="adminSettingsButton"',
            'id="adminSettingsDropdown"',
            'Log Out',
            'cec-library-renewal-requests:',
            'cec-library-print-scan-requests:',
        ):
            self.assertContains(response, content)
        admin_markup = response.content.decode()
        profile_menu = admin_markup.split(
            '<div class="admin-profile-dropdown" id="adminProfileMenu"', 1
        )[1].split('</div>', 1)[0]
        self.assertIn('Edit Profile', profile_menu)
        self.assertNotIn('Log Out', profile_menu)
        self.assertContains(response, 'Export Reports')
        self.assertContains(response, 'Inventory Alerts &amp; Tasks')
        self.assertContains(response, 'Pending Room 204 Reservation')
        self.assertContains(response, 'id="adminMenuToggle"')
        self.assertContains(response, 'admin-logo-placeholder')
        self.assertContains(response, 'admin-avatar-placeholder')
        self.assertContains(response, 'admin-dashboard-page')
        self.assertContains(response, '/static/accounts/css/admin.css')
        self.assertNotContains(response, '<style>')
        self.assertNotContains(response, '/static/accounts/css/shared.css')
        assert_only_college_logo_images(self, response)
        transactions_response = self.client.get(reverse('admin_transactions'))
        self.assertEqual(transactions_response.status_code, 200)
        for content in (
            'All Transactions',
            'Back to Dashboard',
            'Borrower (name and ID)',
            'transactionSearch',
            'transactionTypeFilter',
            'transactionStatusFilter',
            'transactionDateFrom',
            'transactionDateTo',
            'No transactions found',
            'transactionsPrevious',
            'transactionsNext',
            'accounts/js/admin-transactions.js',
        ):
            self.assertContains(transactions_response, content)
        self.assertContains(transactions_response, '/static/accounts/css/admin.css')
        self.assertNotContains(transactions_response, '<style>')

    def test_admin_profile_is_admin_only_and_renders_sample_profile(self):
        self.assertRedirects(
            self.client.get(reverse('admin_profile')),
            reverse('login'),
            fetch_redirect_response=False,
        )

        self.client.force_login(self.student)
        self.assertRedirects(
            self.client.get(reverse('admin_profile')),
            reverse('home'),
            fetch_redirect_response=False,
        )
        self.client.post(reverse('logout'))

        self.client.post(
            reverse('login_authenticate'),
            {'identifier': 'EMP-2024-0082', 'password': 'Admin123', 'role': 'admin'},
        )
        response = self.client.get(reverse('admin_profile'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '/static/accounts/css/admin.css')
        self.assertNotContains(response, '<style>')
        for content in (
            'Maria Elena Santos',
            'EMP-2024-0082',
            'Administrative Profile &amp; Credentials',
            'System Activity Summary',
            'Security &amp; Access Controls',
            'Recent Administrative Activity',
            'View Admin QR Pass',
            '15 Minutes',
            'id="editProfilePicture"',
            'Edit Profile Picture',
            'id="profilePictureModal"',
            'Take Photo',
            'Upload Picture',
            'Switch Camera',
            'The picture must be 5 MB or smaller.',
        ):
            self.assertContains(response, content)
        assert_only_college_logo_images(self, response)
        self.assertContains(self.client.get(reverse('admin_home')), reverse('admin_profile'))

    def test_student_dashboard_requires_student_login(self):
        response = self.client.get(reverse('home'))

        self.assertRedirects(response, reverse('login'), fetch_redirect_response=False)

        response = self.client.get(reverse('admin_home'))
        self.assertRedirects(response, reverse('login'), fetch_redirect_response=False)
        self.assertRedirects(
            self.client.get(reverse('admin_transactions')),
            reverse('login'),
            fetch_redirect_response=False,
        )

        self.client.post(
            reverse('login_authenticate'),
            {
                'identifier': '2022-0481',
                'password': 'Student123',
                'role': 'student',
            },
        )
        self.assertRedirects(
            self.client.get(reverse('admin_transactions')),
            reverse('home'),
            fetch_redirect_response=False,
        )

    def test_student_dashboard_renders_sample_library_data(self):
        login_response = self.client.post(
            reverse('login_authenticate'),
            {
                'identifier': '2022-0481',
                'password': 'Student123',
                'role': 'student',
            },
        )
        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(login_response.json()['redirect_url'], reverse('home'))
        response = self.client.get(reverse('home'))

        self.assertContains(response, 'Kyle S.')
        self.assertNotContains(response, 'Juan Dela Cruz')
        self.assertContains(response, '2022-0481')
        self.assertNotContains(response, '2023-01452')
        self.assertContains(response, 'Philippine History')
        self.assertContains(response, 'CEC Historical Press')
        self.assertContains(response, 'P. Santos')
        self.assertContains(response, 'M. Cruz')
        self.assertContains(response, 'Modern Web Engineering')
        self.assertContains(response, 'id="reservationRows"')
        self.assertContains(response, 'cec-library-admin-reservations')
        self.assertContains(response, 'Reserve To Study')
        self.assertContains(response, 'Room 204 Available')
        self.assertContains(response, 'id="reservationModal"')
        self.assertContains(response, 'Confirm Reservation')
        self.assertContains(response, 'id="reservationDate" type="date"')
        self.assertContains(response, 'id="reservationStart" type="time"')
        self.assertContains(response, 'id="reservationEnd" type="time"')
        self.assertContains(response, 'Renew Books')
        self.assertContains(response, 'id="renewBooksButton"')
        self.assertContains(response, 'id="renewalModal"')
        self.assertContains(response, 'Select All Eligible')
        self.assertContains(response, 'Renew Selected')
        self.assertContains(response, 'Please select a book to renew.')
        self.assertContains(response, 'Maximum of 2 renewals reached.')
        self.assertContains(response, 'Reserved by another student.')
        self.assertContains(response, 'id="askLibraryAdminButton"')
        self.assertContains(response, 'Ask Library Admin')
        self.assertContains(response, 'id="askLibraryAdminModal"')
        self.assertContains(response, 'Book Request')
        self.assertContains(response, 'Account Concern')
        self.assertContains(response, 'id="libraryAdminMessage"')
        self.assertContains(response, 'This field is required.')
        self.assertContains(response, 'Your message has been sent to the Library Admin.')
        self.assertNotContains(response, 'Ask a Librarian')
        self.assertContains(response, 'id="savedReadingListButton"')
        self.assertContains(response, 'id="savedReadingListCount" aria-live="polite">0 items')
        self.assertContains(response, 'id="savedReadingListModal"')
        self.assertContains(response, 'No saved books yet.')
        self.assertContains(response, 'data-saved-filter="E-Book"')
        self.assertContains(response, 'Undo')
        self.assertContains(response, 'class="save-book-button" data-save-book type="button', count=4)
        self.assertContains(response, 'id="printScanRequestButton"')
        self.assertContains(response, 'id="printScanRequestModal"')
        self.assertContains(response, 'id="printRequestTab"')
        self.assertContains(response, 'id="scanRequestTab"')
        self.assertContains(response, 'accept=".pdf,.docx,.jpg,.jpeg,.png"')
        self.assertContains(response, 'id="printRequestPageRange"')
        self.assertContains(response, 'id="scanDocumentTitle"')
        self.assertContains(response, 'id="printScanRequestSummary"')
        self.assertContains(response, 'id="printScanRequestList"')
        self.assertContains(response, 'Ready for Pickup')
        self.assertContains(response, 'Request submitted')
        actions_markup = response.content.decode()
        action_positions = [
            actions_markup.index('id="reserveStudyRoomButton"'),
            actions_markup.index('id="renewBooksButton"'),
            actions_markup.index('id="askLibraryAdminButton"'),
            actions_markup.index('id="savedReadingListButton"'),
            actions_markup.index('id="libraryPassButton"'),
            actions_markup.index('id="printScanRequestButton"'),
        ]
        self.assertEqual(action_positions, sorted(action_positions))
        self.assertContains(response, 'data-filter="research-papers"')
        self.assertContains(response, 'data-filter="journals"')
        self.assertContains(response, 'id="dashboardSearch"')
        self.assertContains(response, 'Search the library catalog: books, e-resources, journals, thesis...')
        self.assertContains(response, 'id="profileNavButton"')
        for content in (
            'id="notificationButton"',
            'id="notificationBadge"',
            'id="notificationPanel"',
            'Notifications',
            'Mark all as read',
            'id="allNotificationsTab"',
            'id="unreadNotificationsTab"',
            'No new notifications.',
            '"Philippine History & Culture" is due in 3 days.',
            'Your Study Room 204 booking is confirmed.',
            'Your print request is ready at the library desk.',
            '"Introduction to Computer Networks" was renewed.',
            'id="settingsButton"',
            'id="settingsDropdown"',
            'id="logoutButton"',
            'cec-library-renewal-requests:',
            'cec-library-print-scan-requests:',
        ):
            self.assertContains(response, content)
        student_markup = response.content.decode()
        profile_menu = student_markup.split(
            '<div class="profile-dropdown" id="profileMenu"', 1
        )[1].split('</div>', 1)[0]
        self.assertIn('Edit Profile', profile_menu)
        self.assertNotIn('Log Out', profile_menu)
        self.assertContains(response, 'Your reservation request was sent')
        self.assertContains(response, '4.5 out of 5 stars')
        self.assertContains(response, 'Available • Main Library')
        self.assertContains(response, 'Digital ID &amp; Library Pass')
        self.assertContains(response, 'Connect Us')
        self.assertContains(response, '© Cebu Eastern College Library. All Rights Reserved. | Leon Kilat St., Cebu City, Philippines')
        self.assertContains(response, '/static/accounts/css/student.css')
        self.assertNotContains(response, '/static/accounts/css/shared.css')
        self.assertNotContains(response, '<style>')
        self.assertContains(response, '<script>')
        assert_only_college_logo_images(self, response)
