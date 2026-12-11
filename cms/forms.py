from wagtail.admin.forms.auth import LoginForm


class LocalLoginForm(LoginForm):
    """Use Wagtail's normal authentication and safe redirect validation."""
