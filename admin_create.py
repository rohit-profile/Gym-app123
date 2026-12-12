
#!/usr/bin/env python

import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("DJANGO_DEBUG", "0")

# ADMIN LOGIN DETAILS
USERNAME = "rohit"
PASSWORD = "Rohit@12345"


def main():
    import django
    django.setup()

    from django.core.management import call_command
    from apps.core.admin_tools import create_admin

    print("\n=== ROHIT GYM ADMIN SETUP ===")

    # Database setup
    print("Setting up database...")
    call_command("migrate", verbosity=0, interactive=False)

    # Gym setup
    print("Setting up gym...")
    call_command("setup_gym", verbosity=0)

    # Create or reset admin
    print("Creating admin login...")

    try:
        result = create_admin(
            USERNAME,
            PASSWORD,
            reset=True
        )

    except ValueError as exc:
        print("\nERROR:", exc)
        sys.exit(1)

    print("\n================================")
    print("       ADMIN LOGIN READY")
    print("================================")
    print("Login ID :", USERNAME)
    print("Password :", PASSWORD)
    print("Status   :", result)
    print("================================")
    print("\nNow open: http://127.0.0.1:8000/")


if __name__ == "__main__":
    main()
