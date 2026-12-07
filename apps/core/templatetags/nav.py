"""{% nav_url 'app:name' %} renders '#' until the URL exists. STAND-IN (owner M1)."""
from django import template
from django.urls import NoReverseMatch, reverse

register = template.Library()


@register.simple_tag
def nav_url(name, *args):
    try:
        return reverse(name, args=args)
    except NoReverseMatch:
        return "#"
