from django.http import HttpResponse

from cms.demo_middleware import DemoHeadersMiddleware


def test_demo_responses_discourage_indexing_without_changing_body():
    response = DemoHeadersMiddleware(lambda request: HttpResponse("demo"))(object())
    assert response.content == b"demo"
    assert response["X-Robots-Tag"] == "noindex, nofollow, noarchive"
