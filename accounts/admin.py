from django.contrib import admin

from accounts.models import Book


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'category', 'is_available')
    list_filter = ('category', 'is_available')
    search_fields = ('title', 'author', 'category', 'isbn')
