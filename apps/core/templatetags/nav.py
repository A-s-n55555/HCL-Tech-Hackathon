"""{% nav_url 'catalog:list' %} renders '#' until the target URL exists, so base.html never breaks
while other members are still building their pages. Registered as a template builtin. Owner: M1."""
from django import template
from django.urls import NoReverseMatch, reverse

register = template.Library()


@register.simple_tag
def nav_url(name, *args, **kwargs):
    try:
        return reverse(name, args=args or None, kwargs=kwargs or None)
    except NoReverseMatch:
        return "#"


@register.simple_tag(takes_context=True)
def nav_active(context, *prefixes):
    """'active' when the current path starts with one of the given URL names' paths."""
    request = context.get("request")
    if request is None:
        return ""
    for name in prefixes:
        try:
            url = reverse(name)
        except NoReverseMatch:
            continue
        if url != "/" and request.path.startswith(url):
            return "active"
    return ""
