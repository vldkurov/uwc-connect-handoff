from wagtail import blocks
from wagtail.images.blocks import ImageChooserBlock


class PhotoBlock(blocks.StructBlock):
    image = ImageChooserBlock()
    alt_text = blocks.CharBlock(
        help_text="Describe what matters in this image for a screen reader."
    )
    caption = blocks.CharBlock(required=False)

    class Meta:
        template = "blocks/photo.html"
        icon = "image"


class LinkBlock(blocks.StructBlock):
    label = blocks.CharBlock()
    url = blocks.URLBlock()

    class Meta:
        template = "blocks/link.html"
        icon = "link"


class CalloutBlock(blocks.StructBlock):
    title = blocks.CharBlock()
    text = blocks.TextBlock()

    class Meta:
        template = "blocks/callout.html"
        icon = "info-circle"


class PathwayBlock(blocks.StructBlock):
    title = blocks.CharBlock()
    description = blocks.TextBlock()
    page = blocks.PageChooserBlock()
    icon = blocks.ChoiceBlock(
        choices=[
            ("arrival", "Arriving"),
            ("home", "Home"),
            ("heart", "Support"),
            ("people", "Community"),
        ]
    )

    class Meta:
        icon = "link"


class FeatureBlock(blocks.StructBlock):
    page = blocks.PageChooserBlock()
    label = blocks.CharBlock()
    description = blocks.TextBlock()
    image = ImageChooserBlock()
    alt_text = blocks.CharBlock()

    class Meta:
        icon = "image"


class ContentStream(blocks.StreamBlock):
    heading = blocks.CharBlock(template="blocks/heading.html", icon="title")
    paragraph = blocks.TextBlock(
        template="blocks/paragraph.html",
        icon="pilcrow",
        help_text="Plain text. Paragraphs and line breaks are preserved.",
    )
    rich_text = blocks.RichTextBlock(
        features=["bold", "italic", "h3", "ol", "ul", "link"], template="blocks/rich_text.html"
    )
    photo = PhotoBlock()
    link = LinkBlock()
    callout = CalloutBlock()
