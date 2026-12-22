"""Readable photo credits. Wikimedia returns the photographer as HTML, which must never reach a caption."""
import html
import re
from urllib.parse import unquote

SUFFIX = " / Wikimedia Commons"
BROKEN = re.compile(r"href=|class=|title=|</?\w+[ >]")


def artist_name(value):
    """Visible photographer name from Wikimedia's HTML 'Artist' field."""
    text = re.sub(r"<(style|script)\b.*?</\1>", " ", value or "", flags=re.S | re.I)
    text = html.unescape(re.sub(r"<[^>]*>", " ", text))
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([,.;)])", r"\1", text)
    if len(text) > 80:
        text = text[:80].rsplit(" ", 1)[0]
    return text or "Unknown"


def repair(credit, photo_id=""):
    """Fix a credit saved before names were cleaned (tags lost their <> and were cut at 80 characters)."""
    if not credit or not BROKEN.search(credit):
        return credit
    head, sep, licence = credit.rpartition(SUFFIX)
    if not sep:
        head, licence = credit, ""
    user = re.search(r"User:([^\"&/?#]+)[\"&/?#]", head)
    if user:
        name = unquote(html.unescape(user.group(1))).replace("_", " ").strip()
    elif str(photo_id).startswith("wikimedia-"):
        # No complete name was saved, so point to the photo's own page, which names the photographer.
        name = "commons.wikimedia.org/?curid=" + str(photo_id).split("-", 1)[1]
    else:
        name = "Unknown"
    return f"{name}{SUFFIX}{licence}"
