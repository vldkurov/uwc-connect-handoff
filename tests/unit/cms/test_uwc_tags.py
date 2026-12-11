from django.http import QueryDict

from cms.templatetags.uwc_tags import query_string


def test_pagination_preserves_and_encodes_the_existing_filter():
    request = type("Request", (), {"GET": QueryDict("q=hello+world&division=one&page=1")})()
    result = query_string({"request": request}, page=2)
    assert QueryDict(result[1:]) == QueryDict("q=hello+world&division=one&page=2")


from cms.templatetags.uwc_tags import editorial_text, topic_label


def test_original_markdown_is_readable_without_executing_html_or_urls():
    rendered = editorial_text(
        "**Original bold**\n\n- one\n- two\n\n<script>alert(1)</script>\n\n[unsafe](javascript:alert(1))"
    )
    assert "<strong>Original bold</strong>" in rendered
    assert "<li>one</li>" in rendered
    assert "<script>" not in rendered
    assert 'href="javascript:' not in rendered


def test_topic_labels_use_the_current_ui_language():
    page = type(
        "Page", (), {"topic": "community", "get_topic_display": lambda self: "Community & culture"}
    )()
    assert (
        topic_label({"ui": {"culture": "Спільнота та культура"}}, page) == "Спільнота та культура"
    )


def test_payment_link_filter_recognises_paypal_without_matching_lookalike_domains():
    from cms.templatetags.uwc_tags import paypal_payment_link

    assert paypal_payment_link("http://paypal.me/UkrWelCen")
    assert paypal_payment_link("https://www.paypal.com/donate/")
    assert not paypal_payment_link("https://paypal.me.evil.example/recipient")
    assert not paypal_payment_link("https://example.org/?next=https://paypal.me/UkrWelCen")
    assert not paypal_payment_link("http://[invalid")
