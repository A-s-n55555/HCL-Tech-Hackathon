#!/usr/bin/env python
"""Django command-line entry point. STAND-IN (owner M1): M1's version wins on merge."""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
