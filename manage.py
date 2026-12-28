#!/usr/bin/env python
"""Run Django's administrative commands from the command line."""
import os
import secrets
import sys


def configure_local_runserver():
    if len(sys.argv) < 2 or sys.argv[1] != 'runserver':
        return

    host = next(
        (argument for argument in sys.argv[2:] if not argument.startswith('-')),
        None,
    )
    if host and not (
        host.isdigit()
        or host.startswith(('localhost:', '127.0.0.1:'))
    ):
        return

    os.environ.setdefault('DJANGO_DEBUG', 'true')
    os.environ.setdefault('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1')
    if not os.environ.get('DJANGO_SECRET_KEY'):
        os.environ['DJANGO_SECRET_KEY'] = secrets.token_urlsafe(48)


def main():
    """Run a Django administrative task."""
    configure_local_runserver()
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Django could not be imported. Check that it is installed and "
            "available on PYTHONPATH. If you use a virtual environment, "
            "make sure it is active."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
