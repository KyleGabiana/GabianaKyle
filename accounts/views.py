from datetime import date

from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from accounts.models import Book, LibraryAccount


DEMO_ACCOUNTS = {
    '2022-0481': {
        'password': 'Student123',
        'role': 'student',
        'name': 'Kyle S.',
    },
    'emp-2024-0082': {
        'password': 'Admin123',
        'role': 'admin',
        'name': 'Library Admin',
    },
}
DEMO_STUDENT_RECORDS = {
    '2022-0481': {
        'name': 'Kyle S.',
        'fullName': 'Kyle S. Santos',
        'schoolId': '2022-0481',
        'course': 'BS Information Technology',
        'yearLevel': '3rd Year',
        'loans': [
            {
                'title': 'Philippine History & Culture',
                'author': 'CEC Historical Press',
                'borrowedOn': 'Jan 03',
                'dueDate': 'Jan 18',
                'daysLeft': 3,
                'renewalsUsed': 0,
                'reservedByOtherStudent': False,
            },
            {
                'title': 'Introduction to Computer Networks',
                'author': 'P. Santos',
                'borrowedOn': 'Jan 05',
                'dueDate': 'Jan 25',
                'daysLeft': 10,
                'renewalsUsed': 0,
                'reservedByOtherStudent': True,
            },
            {
                'title': 'Data Structures & Algorithms',
                'author': 'M. Cruz',
                'borrowedOn': 'Jan 10',
                'dueDate': 'Feb 02',
                'daysLeft': 18,
                'renewalsUsed': 2,
                'reservedByOtherStudent': False,
            },
        ],
        'reservations': ['Study Room', 'Book Hold'],
        'unpaidFines': 0,
    },
}


def _library_pass_details(account, name, course, year_level):
    valid_until = date(2027, 10, 31)
    school_id = account['schoolId']
    return {
        'name': 'Kyle S. Santos' if school_id == '2022-0481' else name,
        'student_id': school_id,
        'course': course or 'BS Information Technology',
        'year_level': year_level or '3rd Year',
        'member_since': 'Aug 2022',
        'valid_until': valid_until.strftime('%b %Y'),
        'expired': date.today() > valid_until,
    }


COMING_SOON_PAGES = {
    'catalog': ('Catalog Management', 'admin'),
    'borrowers': ('Borrowers', 'admin'),
    'admin-profile': ('Admin Profile', 'admin'),
    'settings': ('System Settings', 'admin'),
    'new-book': ('Add New Book', 'admin'),
    'circulation': ('Issue / Return Book', 'admin'),
    'catalog-audit': ('Catalog Audit', 'admin'),
    'renewal': ('Book Renewal', 'student'),
    'study-room': ('Study Room Reservation', 'student'),
    'librarian-help': ('Ask Library Admin', 'student'),
    'reading-list': ('Saved Reading List', 'student'),
    'printing': ('Print & Scan Request', 'student'),
    'library-pass': ('Digital ID & Library Pass', 'student'),
}


def _library_account(request):
    if request.user.is_authenticated:
        profile = LibraryAccount.objects.filter(user=request.user).first()
        if request.user.is_superuser:
            role = 'admin'
        elif profile:
            role = profile.role
        elif not request.user.is_staff:
            role = 'student'
        else:
            return None

        return {
            'id': request.user.pk,
            'name': request.user.get_full_name() or request.user.username,
            'schoolId': request.user.username,
            'role': role,
            'active': request.user.is_active,
            'mustChangePassword': profile.must_change_password if profile else False,
        }

    account = request.session.get('library_account')
    return account if isinstance(account, dict) else None


def _recent_accounts():
    return [
        {
            'id': profile.pk,
            'name': profile.user.get_full_name() or profile.user.username,
            'schoolId': profile.user.username,
            'role': profile.role,
            'createdDate': profile.created_at.strftime('%b %d, %Y'),
            'createdBy': profile.created_by or 'Admin',
            'active': profile.user.is_active,
        }
        for profile in LibraryAccount.objects.select_related('user').order_by('-created_at')[:20]
    ]


def landing(request):
    search = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()
    account = _library_account(request)
    books = Book.objects.all()

    if search:
        books = books.filter(
            Q(title__icontains=search)
            | Q(author__icontains=search)
            | Q(category__icontains=search)
        )
    if category:
        books = books.filter(category__iexact=category)

    categories = (
        Book.objects.order_by('category')
        .values_list('category', flat=True)
        .distinct()[:4]
    )
    return render(
        request,
        'accounts/landing.html',
        {
            'books': books.order_by('-created_at')[:5],
            'categories': categories,
            'search': search,
            'selected_category': category,
            'saved_list_owner': (
                account.get('schoolId')
                if account and account.get('role') == 'student'
                else None
            ),
        },
    )


@require_GET
def login_choice(request):
    account = _library_account(request)
    if account and account['role'] == 'student' and not account.get('mustChangePassword'):
        return redirect('home')
    return render(
        request,
        'accounts/login.html',
        {
            'initial_account': account,
            'initial_accounts': _recent_accounts() if account and account['role'] == 'admin' else [],
            'registration_type': 'student',
            'registration_route': '',
        },
    )


@require_GET
def register_demo(request):
    return redirect('login')


@require_GET
def account_registration(request, role):
    account = _library_account(request)
    if not account or account['role'] != 'admin':
        return redirect('login')
    if role not in ('student', 'admin'):
        return redirect('admin_home')

    return render(
        request,
        'accounts/login.html',
        {
            'initial_account': account,
            'initial_accounts': _recent_accounts(),
            'registration_type': role,
            'registration_route': 'account-management',
        },
    )


@require_POST
def login_authenticate(request):
    identifier = request.POST.get('identifier', '').strip()
    password = request.POST.get('password', '')
    role = request.POST.get('role', '')
    remember = request.POST.get('remember', '') == 'on'

    if not identifier or not password:
        return JsonResponse({'message': 'This field is required.'}, status=400)
    if role not in ('student', 'admin'):
        return JsonResponse({'message': 'Incorrect ID or password.'}, status=400)

    demo_account = DEMO_ACCOUNTS.get(identifier.casefold())
    if (
        demo_account
        and demo_account['role'] == role
        and demo_account['password'] == password
    ):
        logout(request)
        request.session['library_account'] = {
            'id': identifier,
            'name': demo_account['name'],
            'schoolId': identifier,
            'role': role,
            'active': True,
            'demo': True,
            'mustChangePassword': False,
        }
        request.session.set_expiry(60 * 60 * 24 * 14 if remember else 0)
        request.session['must_change_password'] = False
        destination = 'home' if role == 'student' else 'admin_home'
        return JsonResponse({
            'redirect_url': reverse(destination),
            'must_change_password': False,
        })

    user_model = get_user_model()
    user = user_model.objects.filter(
        Q(username__iexact=identifier) | Q(email__iexact=identifier),
        is_active=True,
    ).first()
    authenticated_user = (
        authenticate(request, username=user.username, password=password)
        if user
        else None
    )
    if authenticated_user is None:
        return JsonResponse({'message': 'Incorrect ID or password.'}, status=401)

    profile = LibraryAccount.objects.filter(user=authenticated_user).first()
    user_role = (
        'admin'
        if authenticated_user.is_superuser
        else profile.role
        if profile
        else 'student'
        if not authenticated_user.is_staff
        else None
    )
    if user_role != role:
        return JsonResponse({'message': 'Incorrect ID or password.'}, status=401)

    login(request, authenticated_user)
    request.session['library_account'] = {
        'id': authenticated_user.pk,
        'name': authenticated_user.get_full_name() or authenticated_user.username,
        'schoolId': authenticated_user.username,
        'role': user_role,
        'active': True,
        'mustChangePassword': profile.must_change_password if profile else False,
    }
    request.session.set_expiry(60 * 60 * 24 * 14 if remember else 0)
    destination = 'home' if user_role == 'student' else 'admin_home'
    must_change_password = bool(profile and profile.must_change_password)
    request.session['must_change_password'] = must_change_password
    return JsonResponse({
        'redirect_url': (
            f"{reverse('login')}#change-password"
            if must_change_password
            else reverse(destination)
        ),
        'must_change_password': must_change_password,
    })


@require_POST
def change_library_password(request):
    current_account = _library_account(request)
    if (
        not current_account
        or current_account['role'] != 'student'
        or not current_account.get('mustChangePassword')
        or not request.user.is_authenticated
    ):
        return JsonResponse({'message': 'This password change is not available.'}, status=403)

    new_password = request.POST.get('newPassword', '')
    confirmation = request.POST.get('confirmPassword', '')
    temporary_password = request.POST.get('currentTemporaryPassword', '')
    if not new_password or not confirmation:
        return JsonResponse({'message': 'This field is required.'}, status=400)
    if len(new_password) < 8:
        return JsonResponse({'message': 'Choose a password with at least 8 characters.'}, status=400)
    if new_password != confirmation:
        return JsonResponse({'message': 'The new passwords do not match.'}, status=400)
    if temporary_password and not request.user.check_password(temporary_password):
        return JsonResponse({'message': 'The temporary password does not match.'}, status=400)

    profile = LibraryAccount.objects.get(user=request.user)
    request.user.set_password(new_password)
    request.user.save(update_fields=['password'])
    profile.must_change_password = False
    profile.save(update_fields=['must_change_password'])
    update_session_auth_hash(request, request.user)
    request.session['library_account']['mustChangePassword'] = False
    request.session['must_change_password'] = False
    return JsonResponse({'redirect_url': reverse('home')})


@require_POST
def create_library_account(request):
    current_account = _library_account(request)
    if not current_account or current_account['role'] != 'admin':
        return JsonResponse({'message': 'Admin access is required.'}, status=403)

    full_name = request.POST.get('fullName', '').strip()
    school_id = request.POST.get('schoolId', '').strip()
    email = request.POST.get('email', '').strip().casefold()
    role = request.POST.get('role', '')
    course = request.POST.get('course', '').strip()
    year_level = request.POST.get('yearLevel', '').strip()
    temporary_password = request.POST.get('temporaryPassword', '')
    school_id_checked = request.POST.get('schoolIdChecked') == 'on'

    if (
        not full_name
        or not school_id
        or not email
        or not temporary_password
        or not school_id_checked
        or role not in ('student', 'admin')
        or (role == 'student' and (not course or not year_level))
    ):
        return JsonResponse(
            {'message': 'Complete every required field and confirm the school ID.'},
            status=400,
        )
    try:
        validate_email(email)
    except ValidationError:
        return JsonResponse({'message': 'Enter a valid institutional email.'}, status=400)
    if not email.endswith('@cebueasterncollege.edu.ph'):
        return JsonResponse(
            {'message': 'Use an email ending in @cebueasterncollege.edu.ph.'},
            status=400,
        )
    if len(temporary_password) < 8:
        return JsonResponse(
            {'message': 'The temporary password must be at least 8 characters.'},
            status=400,
        )

    user_model = get_user_model()
    if user_model.objects.filter(
        Q(username__iexact=school_id) | Q(email__iexact=email)
    ).exists():
        return JsonResponse(
            {'message': 'That school ID or email is already in use.'},
            status=400,
        )

    first_name, _, last_name = full_name.partition(' ')
    try:
        with transaction.atomic():
            user = user_model.objects.create_user(
                username=school_id,
                email=email,
                password=temporary_password,
                first_name=first_name,
                last_name=last_name,
                is_staff=role == 'admin',
                is_superuser=role == 'admin',
            )
            profile = LibraryAccount.objects.create(
                user=user,
                role=role,
                course=course if role == 'student' else '',
                year_level=year_level if role == 'student' else '',
                created_by=current_account['name'],
                must_change_password=role == 'student',
            )
    except IntegrityError:
        return JsonResponse(
            {'message': 'That school ID or email is already in use.'},
            status=400,
        )

    return JsonResponse({
        'account': {
            'id': profile.pk,
            'name': full_name,
            'schoolId': user.username,
            'role': role,
            'createdDate': profile.created_at.strftime('%b %d, %Y'),
            'createdBy': profile.created_by,
            'active': True,
        },
        'temporaryPassword': temporary_password,
    }, status=201)


@require_POST
def deactivate_library_account(request, account_id):
    current_account = _library_account(request)
    if not current_account or current_account['role'] != 'admin':
        return JsonResponse({'message': 'Admin access is required.'}, status=403)

    profile = LibraryAccount.objects.select_related('user').filter(pk=account_id).first()
    if not profile:
        return JsonResponse({'message': 'Account not found.'}, status=404)
    if profile.user_id == current_account['id']:
        return JsonResponse({'message': 'You cannot deactivate your own account.'}, status=400)
    if profile.role == 'admin' and get_user_model().objects.filter(
        is_superuser=True,
        is_active=True,
    ).count() <= 1:
        return JsonResponse({'message': 'At least one active admin account is required.'}, status=400)

    profile.user.is_active = False
    profile.user.save(update_fields=['is_active'])
    return JsonResponse({'success': True})


@require_GET
def coming_soon(request, section):
    account = _library_account(request)
    page = COMING_SOON_PAGES.get(section)
    if not account or not page:
        return redirect('login')
    title, required_role = page
    if account['role'] != required_role:
        return redirect('home' if account['role'] == 'student' else 'admin_home')
    return render(
        request,
        'accounts/coming_soon.html',
        {
            'title': title,
            'dashboard_url': reverse('home' if required_role == 'student' else 'admin_home'),
        },
    )


def _role_login(request, *, staff):
    if request.method != 'POST':
        return None

    user = authenticate(
        request,
        username=request.POST.get('username', '').strip(),
        password=request.POST.get('password', ''),
    )
    if user is None:
        messages.error(request, "We couldn't verify that username and password.")
        return None

    if user.is_staff != staff or (staff and not user.is_superuser):
        if staff:
            messages.error(request, 'This account does not have administrator access.')
        else:
            messages.error(request, 'This account does not have student access.')
        return None

    login(request, user)
    request.session['library_account'] = {
        'id': user.pk,
        'name': user.get_full_name() or user.username,
        'schoolId': user.username,
        'role': 'admin' if staff else 'student',
        'active': True,
        'mustChangePassword': False,
    }
    return redirect('admin_home' if staff else 'home')


@require_GET
def student_login(request):
    account = _library_account(request)
    if account and account['role'] == 'student':
        return redirect('home')
    if account and account['role'] == 'admin':
        return redirect('admin_home')
    return render(request, 'accounts/student_login.html')


def admin_login(request):
    account = _library_account(request)
    if account and account['role'] == 'admin':
        return redirect('admin_home')

    response = _role_login(request, staff=True)
    if response is not None:
        return response

    return render(request, 'accounts/admin_login.html')


@require_GET
@never_cache
def student_home(request):
    account = _library_account(request)
    if not account:
        return redirect('login')
    if account['role'] != 'student':
        return redirect('admin_home')
    if account.get('mustChangePassword'):
        return redirect(f"{reverse('login')}#change-password")

    school_id = account['schoolId']
    record = DEMO_STUDENT_RECORDS.get(school_id)
    if record is None:
        profile = None
        if isinstance(account['id'], int):
            profile = None
            if isinstance(account['id'], int):
                profile = LibraryAccount.objects.filter(user_id=account['id']).first()
        record = {
            'name': account['name'],
            'schoolId': school_id,
            'course': profile.course if profile else '',
            'yearLevel': profile.year_level if profile else '',
            'loans': [],
            'reservations': [],
            'unpaidFines': 0,
        }
    return render(
        request,
        'accounts/student_home.html',
        {
            'student_record': record,
            'library_pass': _library_pass_details(
                account,
                record.get('fullName') or record['name'],
                record.get('course'),
                record.get('yearLevel'),
            ),
        },
    )


@require_GET
@never_cache
def student_profile(request):
    account = _library_account(request)
    if not account:
        return redirect('login')
    if account['role'] != 'student':
        return redirect('admin_home')
    if account.get('mustChangePassword'):
        return redirect(f"{reverse('login')}#change-password")

    profile = None
    if isinstance(account['id'], int):
        profile = LibraryAccount.objects.filter(user_id=account['id']).first()
    profile_name = (
        'Kyle Santos'
        if account['schoolId'] == '2022-0481'
        else account['name'] if account['name'] != account['schoolId'] else 'Library Student'
    )
    profile_course = profile.course if profile else 'BS Information Technology'
    profile_year = profile.year_level if profile else '3rd Year'
    return render(
        request,
        'accounts/student_profile.html',
        {
            'profile_name': profile_name,
            'profile_id': account['schoolId'],
            'profile_course': profile_course,
            'profile_year': profile_year,
            'library_pass': _library_pass_details(
                account,
                'Kyle S. Santos' if account['schoolId'] == '2022-0481' else profile_name,
                profile_course,
                profile_year,
            ),
        },
    )


@require_GET
@never_cache
def admin_home(request):
    account = _library_account(request)
    if not account:
        return redirect('login')
    if account['role'] != 'admin':
        return redirect('home')
    return render(request, 'accounts/admin_home.html')


@require_GET
@never_cache
def admin_transactions(request):
    account = _library_account(request)
    if not account:
        return redirect('login')
    if account['role'] != 'admin':
        return redirect('home')
    return render(request, 'accounts/admin_transactions.html')


@require_GET
@never_cache
def admin_profile(request):
    account = _library_account(request)
    if not account:
        return redirect('login')
    if account['role'] != 'admin':
        return redirect('home')
    return render(request, 'accounts/admin_profile.html')


@require_POST
def logout_view(request):
    logout(request)
    return redirect('login')
