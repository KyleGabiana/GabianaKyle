from django.conf import settings
from django.db import models


class Book(models.Model):
    title = models.CharField(max_length=200)
    author = models.CharField(max_length=150)
    category = models.CharField(max_length=80)
    isbn = models.CharField(max_length=20, blank=True)
    description = models.TextField(blank=True)
    is_available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['title', 'author']

    def __str__(self):
        return f'{self.title} by {self.author}'


class LibraryAccount(models.Model):
    class Role(models.TextChoices):
        STUDENT = 'student', 'Student'
        ADMIN = 'admin', 'Admin'

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='library_account',
    )
    role = models.CharField(max_length=10, choices=Role.choices)
    course = models.CharField(max_length=120, blank=True)
    year_level = models.CharField(max_length=40, blank=True)
    created_by = models.CharField(max_length=150, blank=True)
    must_change_password = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.user.username} ({self.get_role_display()})'
