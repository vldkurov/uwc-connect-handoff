from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from wagtail.admin.panels import FieldPanel, MultiFieldPanel
from wagtail.fields import StreamField
from wagtail.models import Page
from wagtail.search import index

from .blocks import ContentStream, FeatureBlock, PathwayBlock
from .donations import DonationFrequency

TOPICS = [
    ("arriving", "Arriving in the UK"),
    ("settling", "Settling in"),
    ("community", "Community & culture"),
    ("support", "Supporting UWC"),
    ("centre", "Our centre"),
]


class EditorialPage(Page):
    introduction = models.TextField(blank=True)
    hero_image = models.ForeignKey(
        "wagtailimages.Image", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    body = StreamField(ContentStream(), blank=True)
    topic = models.CharField(max_length=20, choices=TOPICS, default="centre")
    legacy_id = models.CharField(max_length=64, blank=True, editable=False, db_index=True)
    source_attribution = models.CharField(max_length=255, blank=True)
    review_required = models.BooleanField(
        default=False,
        help_text="Flag historical or time-sensitive information for editorial verification.",
    )
    reviewed_on = models.DateField(
        null=True,
        blank=True,
        help_text="Date of the last factual review. Set manually after checking the material.",
    )

    content_panels = Page.content_panels + [
        FieldPanel("introduction"),
        FieldPanel("hero_image", heading="Listing image"),
        FieldPanel("body"),
    ]
    promote_panels = Page.promote_panels + [FieldPanel("topic")]
    settings_panels = Page.settings_panels + [
        MultiFieldPanel(
            [
                FieldPanel("review_required"),
                FieldPanel("reviewed_on"),
                FieldPanel("source_attribution"),
            ],
            heading="Editorial provenance & review",
        )
    ]
    search_fields = Page.search_fields + [
        index.SearchField("introduction"),
        index.SearchField("body"),
    ]

    def get_context(self, request, *args, **kwargs):
        request.uwc_language = self.locale.language_code
        return super().get_context(request, *args, **kwargs)

    class Meta:
        abstract = True


class HomePage(EditorialPage):
    template = "cms/home_page.html"
    hero_title = models.TextField(default="Help, heart,\nand home.")
    pathways = StreamField([("pathway", PathwayBlock())], blank=True, max_num=6)
    features = StreamField([("feature", FeatureBlock())], blank=True, max_num=3)
    content_panels = Page.content_panels + [
        FieldPanel("hero_title"),
        FieldPanel("introduction"),
        FieldPanel("hero_image", heading="Homepage photograph"),
        FieldPanel("pathways"),
        FieldPanel("features"),
    ]
    parent_page_types = ["wagtailcore.Page"]
    subpage_types = [
        "cms.CollectionPage",
        "cms.ArticlePage",
        "cms.DirectoryPage",
        "cms.DonationPage",
    ]

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        candidates = [
            block.value["page"]
            for block in list(self.pathways) + list(self.features)
            if block.value["page"]
        ]
        public_ids = set(
            Page.objects.live()
            .public()
            .filter(pk__in=[page.pk for page in candidates])
            .values_list("pk", flat=True)
        )
        for field in ("pathways", "features"):
            context[f"published_{field}"] = [
                block
                for block in getattr(self, field)
                if block.value["page"] and block.value["page"].pk in public_ids
            ]
        return context


class CollectionPage(EditorialPage):
    template = "cms/collection_page.html"
    collection_kind = models.CharField(
        max_length=20,
        choices=[("guides", "Guides"), ("community", "Community"), ("events", "Events")],
        default="guides",
    )
    content_panels = Page.content_panels + [
        FieldPanel("introduction"),
        FieldPanel("body"),
        FieldPanel("collection_kind"),
    ]
    parent_page_types = ["cms.HomePage"]
    subpage_types = ["cms.ArticlePage", "cms.EventPage"]

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        pages = self.get_children().live().public().specific()
        topic = request.GET.get("topic", "")
        if topic in dict(TOPICS):
            pages = pages.type(ArticlePage).filter(articlepage__topic=topic)
        if self.collection_kind == "events":
            pages = (
                pages.type(EventPage)
                .filter(eventpage__ends_at__gte=timezone.now())
                .order_by("eventpage__starts_at")
            )
        context.update(
            items=Paginator(pages, 9).get_page(request.GET.get("page")), selected_topic=topic
        )
        return context


class ArticlePage(EditorialPage):
    template = "cms/article_page.html"
    parent_page_types = ["cms.HomePage", "cms.CollectionPage"]
    subpage_types = []

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        context["related_pages"] = (
            ArticlePage.objects.live()
            .public()
            .filter(locale=self.locale, topic=self.topic)
            .exclude(pk=self.pk)[:3]
        )
        return context


class DirectoryPage(EditorialPage):
    template = "cms/directory_page.html"
    content_panels = Page.content_panels + [FieldPanel("introduction"), FieldPanel("body")]
    parent_page_types = ["cms.HomePage"]
    subpage_types = ["cms.LocationPage"]

    def get_context(self, request, *args, **kwargs):
        context = super().get_context(request, *args, **kwargs)
        all_places = LocationPage.objects.child_of(self).live().public().order_by("title")
        q = request.GET.get("q", "").strip()[:120]
        division = request.GET.get("division", "")
        places = all_places
        if q:
            places = places.filter(
                Q(title__icontains=q)
                | Q(address__icontains=q)
                | Q(postcode__icontains=q)
                | Q(division_name__icontains=q)
            )
        if division:
            places = places.filter(division_key=division)
        context.update(
            places=Paginator(places, 12).get_page(request.GET.get("page")),
            divisions=list(
                all_places.order_by("division_key")
                .values_list("division_key", "division_name")
                .distinct()
            ),
            directory_query=q,
            selected_division=division,
            total_places=all_places.count(),
        )
        return context


class LocationPage(EditorialPage):
    template = "cms/location_page.html"
    division_key = models.CharField(max_length=100)
    division_name = models.CharField(max_length=255)
    address = models.TextField(blank=True)
    postcode = models.CharField(max_length=24, blank=True)
    contact_phone = models.CharField(max_length=100, blank=True)
    contact_email = models.EmailField(blank=True)
    website = models.URLField(blank=True)
    content_panels = Page.content_panels + [
        FieldPanel("introduction"),
        FieldPanel("body"),
        MultiFieldPanel(
            [FieldPanel("division_key"), FieldPanel("division_name")], heading="Organisation"
        ),
        MultiFieldPanel(
            [
                FieldPanel("address"),
                FieldPanel("postcode"),
                FieldPanel("contact_phone"),
                FieldPanel("contact_email"),
                FieldPanel("website"),
            ],
            heading="Public contact details",
        ),
    ]
    parent_page_types = ["cms.DirectoryPage"]
    subpage_types = []
    search_fields = EditorialPage.search_fields + [
        index.SearchField("address"),
        index.SearchField("postcode"),
        index.SearchField("division_name"),
    ]


class EventPage(EditorialPage):
    template = "cms/event_page.html"
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    venue = models.CharField(max_length=255)
    booking_url = models.URLField(blank=True)
    content_panels = EditorialPage.content_panels + [
        MultiFieldPanel(
            [
                FieldPanel("starts_at"),
                FieldPanel("ends_at"),
                FieldPanel("venue"),
                FieldPanel("booking_url"),
            ],
            heading="Event details",
        ),
    ]
    parent_page_types = ["cms.CollectionPage"]
    subpage_types = []

    def clean(self):
        super().clean()
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "The event must end after it starts."})


class DonationPage(EditorialPage):
    template = "cms/donation_page.html"
    paypal_url = models.URLField(
        blank=True,
        help_text="The organisation’s existing HTTPS PayPal.Me profile. No API keys belong here.",
    )
    suggested_amounts = models.CharField(
        max_length=120,
        default="5, 10, 20, 50",
        help_text="One to six amounts in GBP, separated by commas.",
    )
    content_panels = EditorialPage.content_panels + [
        MultiFieldPanel(
            [FieldPanel("paypal_url"), FieldPanel("suggested_amounts")], heading="Donation options"
        )
    ]
    parent_page_types = ["cms.HomePage"]
    subpage_types = []
    max_count_per_parent = 1

    def clean(self):
        from .donations import parse_suggested_amounts, paypal_profile_url

        super().clean()
        errors = {}
        for field, validator in [
            ("suggested_amounts", parse_suggested_amounts),
            ("paypal_url", paypal_profile_url),
        ]:
            if field == "paypal_url" and not self.paypal_url:
                continue
            try:
                validator(getattr(self, field))
            except ValidationError as exc:
                errors[field] = exc.messages
        if errors:
            raise ValidationError(errors)

    def get_context(self, request, *args, **kwargs):
        from .donations import (
            DONATION_COPY,
            DonationForm,
            parse_suggested_amounts,
            test_mode_enabled,
        )

        context = super().get_context(request, *args, **kwargs)
        context.update(
            giving=DONATION_COPY[self.locale.language_code],
            form=DonationForm(
                presets=parse_suggested_amounts(self.suggested_amounts),
                language=self.locale.language_code,
                allow_recurring=test_mode_enabled(),
            ),
        )
        return context

    def serve(self, request, *args, **kwargs):
        from django.http import HttpResponseNotAllowed
        from django.shortcuts import redirect
        from django.template.response import TemplateResponse
        from .donations import (
            DONATION_COPY,
            DonationForm,
            parse_suggested_amounts,
            paypal_donation_url,
            test_mode_enabled,
        )

        if request.method not in {"GET", "HEAD", "POST"}:
            return HttpResponseNotAllowed(["GET", "HEAD", "POST"])
        if request.method == "POST":
            language = self.locale.language_code
            form = DonationForm(
                request.POST,
                presets=parse_suggested_amounts(self.suggested_amounts),
                language=language,
                allow_recurring=test_mode_enabled(),
            )
            if form.is_valid():
                if test_mode_enabled():
                    from .donation_demo import detail_url, start_test_donation

                    donation = start_test_donation(
                        request,
                        self,
                        form.cleaned_data["amount_value"],
                        form.cleaned_data["frequency"],
                    )
                    return redirect(detail_url(donation))
                if not self.paypal_url:
                    form.add_error(None, DONATION_COPY[language]["unavailable"])
                else:
                    try:
                        return redirect(
                            paypal_donation_url(self.paypal_url, form.cleaned_data["amount_value"])
                        )
                    except ValidationError:
                        form.add_error(None, DONATION_COPY[language]["unavailable"])
            context = self.get_context(request, *args, **kwargs)
            context["form"] = form
            return TemplateResponse(request, self.template, context, status=400)
        return super().serve(request, *args, **kwargs)


class TestDonation(models.Model):
    """A session-owned simulation record, never a real payment or PayPal subscription."""

    class Status(models.TextChoices):
        REVIEW = "REVIEW", "Awaiting confirmation"
        CONFIRMED = "CONFIRMED", "Confirmed (test only)"
        CANCELLED = "CANCELLED", "Cancelled (test only)"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    page = models.ForeignKey(
        DonationPage, on_delete=models.SET_NULL, null=True, related_name="test_donations"
    )
    owner_key = models.UUIDField(editable=False, db_index=True)
    amount = models.DecimalField(max_digits=7, decimal_places=2)
    currency = models.CharField(max_length=3, default="GBP", editable=False)
    frequency = models.CharField(max_length=5, choices=DonationFrequency.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REVIEW)
    is_test = models.BooleanField(default=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    next_occurrence = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        default_permissions = ("view",)
        constraints = [
            models.CheckConstraint(condition=models.Q(is_test=True), name="test_donation_is_test"),
            models.CheckConstraint(
                condition=models.Q(amount__gte=1, amount__lte=10000),
                name="test_donation_valid_amount",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    currency="GBP",
                    frequency__in=DonationFrequency.values,
                    status__in=["REVIEW", "CONFIRMED", "CANCELLED"],
                ),
                name="test_donation_valid_options",
            ),
        ]


class DemoMediaFile(models.Model):
    """Binary media for the small, temporary Render demo; local storage is unchanged."""

    name = models.CharField(max_length=255, primary_key=True)
    content = models.BinaryField()
    size = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    modified_at = models.DateTimeField(auto_now=True)

    class Meta:
        default_permissions = ()


class CloudinaryMediaFile(models.Model):
    """File metadata only; the original bytes and Wagtail renditions live in Cloudinary."""

    name = models.CharField(max_length=255, primary_key=True)
    public_id = models.CharField(max_length=255, unique=True)
    cloud_name = models.CharField(max_length=128)
    size = models.PositiveIntegerField()
    version = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        default_permissions = ()
