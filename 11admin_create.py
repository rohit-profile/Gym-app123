#!/usr/bin/env python
"""Create (or reset) the owner login for the gym.

    python admin_create.py                      asks for Login ID and Password
    python admin_create.py --username rohit     asks only for the password
    python admin_create.py --reset              changes the password of an existing login

Works on your computer and in the Render Shell. Nothing is stored in this file.
"""
import argparse
import getpass
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("DJANGO_DEBUG", os.environ.get("DJANGO_DEBUG", "0"))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--username", help="Login ID for the owner")
    parser.add_argument("--password", help="Password (avoid this: it can be seen in your shell history)")
    parser.add_argument("--reset", action="store_true", help="Change the password if this Login ID already exists")
    args = parser.parse_args()

    import django
    from django.core.exceptions import ImproperlyConfigured

    try:
        django.setup()
    except ImproperlyConfigured as exc:
        sys.exit(f"\n{exc}\nRun setup_windows.bat first (or create the .env file), then run this again.")
    from django.core.management import call_command

    from apps.core.admin_tools import create_admin

    call_command("migrate", verbosity=0, interactive=False)
    call_command("setup_gym", verbosity=0)

    print("\n=== Create the owner login ===")
    username = "Admin@123"
    password = "Rohit@123"
    while True:
        if not password:
            password = getpass.getpass("Password (at least 6 characters): ")
            if password != getpass.getpass("Repeat password: "):
                print("The two passwords are different. Try again.\n")
                password = None
                continue
        try:
            result = create_admin(username, password, reset=args.reset)
        except ValueError as exc:
            print(f"\n{exc}\n")
            if args.password:
                sys.exit(1)
            password = None
            if "Login ID" in str(exc):
                username = input("Login ID (e.g. rohit): ").strip()
            continue
        break
    if result == "exists":
        print(f"\n'{username}' already exists. To change its password run: python admin_create.py --username {username} --reset")
        sys.exit(1)
    print(f"\nDone: owner login '{username}' {'was created' if result == 'created' else 'had its password changed'}.")
    print("Now open the website and sign in with this Login ID and password.")


if __name__ == "__main__":
    main()
