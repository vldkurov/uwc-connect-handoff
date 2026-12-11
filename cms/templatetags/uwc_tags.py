from urllib.parse import urlencode

from django import template
from django.utils.safestring import mark_safe
from markdown_it import MarkdownIt

register = template.Library()


@register.simple_tag(takes_context=True)
def query_string(context, **kwargs):
    params = context["request"].GET.copy()
    for key, value in kwargs.items():
        params[key] = value
    return "?" + urlencode(params)


@register.filter
def editorial_text(value):
    renderer = MarkdownIt("commonmark", {"html": False, "breaks": True})
    return mark_safe(renderer.render(value or ""))


@register.simple_tag(takes_context=True)
def topic_label(context, page):
    key = "culture" if page.topic == "community" else page.topic
    return context["ui"].get(key, page.get_topic_display())


@register.filter
def paypal_payment_link(value):
    from cms.donations import is_paypal_link

    return is_paypal_link(value)
