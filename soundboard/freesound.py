"""Searching Freesound, and crediting what came from it.

Each person uses their own free API key. One key shipped in the app could
be read out of it, the same reason a GitHub token never is.

Only the search needs the key. A result is downloaded from its page
through downloader.fetch_clip() like any other link, so a shared board
fetches it again on a machine with no key at all. That gives Freesound's
high quality MP3 preview; the original file needs an OAuth sign-in.

The licence, author and title are kept inside the sound's "source", next
to the link: every format that carries the link carries them, including
through a version of Soundboard that has never heard of them.
"""

import io
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from .config import APP_VERSION

SEARCH_URL = "https://freesound.org/apiv2/search/"
KEY_URL = "https://freesound.org/apiv2/apply"
FIELDS = "id,name,username,license,duration,url,previews"
PAGE_SIZE = 15
TIMEOUT_S = 15
# Enough of the low quality MP3 for several minutes. A field recording
# can run for hours, and nobody is previewing all of it.
PREVIEW_BYTES = 2 * 1024 * 1024
CREDIT_KEYS = ("title", "author", "license")

# The API describes a licence by its deed's address; its documentation
# says by name. Either one is read.
_LICENSE_NAMES = {
    "attribution": "CC BY",
    "attribution noncommercial": "CC BY-NC",
    "creative commons 0": "CC0",
}


class FreesoundError(Exception):
    """A search that failed, in words for the person who made it."""


def is_web_url(url):
    return isinstance(url, str) and url.startswith(("https://", "http://"))


def license_name(text):
    """"CC BY 4.0" from a licence's address or its Freesound name.
    Anything unrecognised is shown as it came rather than guessed at."""
    text = str(text or "").strip()
    if "/publicdomain/zero/" in text:
        return "CC0"
    match = re.search(r"/licenses/([a-z+-]+)/([\d.]+)", text)
    if match:
        kind, version = match.groups()
        if kind == "sampling+":
            return f"Sampling+ {version}"
        return f"CC {kind.upper()} {version}"
    return _LICENSE_NAMES.get(text.lower(), text) or "unknown licence"


def clip_title(name):
    """A sound's name without the audio extension uploads tend to keep."""
    base, ext = os.path.splitext(name)
    return base if base and ext.lower() in (".wav", ".mp3", ".ogg", ".flac", ".aif", ".aiff", ".m4a") else name


def short_credit(source):
    """"CC BY 4.0, by someone", or None for a clip with no licence kept."""
    if not isinstance(source, dict) or not source.get("license"):
        return None
    return f"{license_name(source['license'])}, by {source.get('author') or 'unknown'}"


def full_credit(source):
    """The line to paste wherever the sound is used: title, author, link
    and licence, and that it was changed when it was."""
    if short_credit(source) is None:
        return None
    line = f"\"{source.get('title') or 'Untitled'}\" by {source.get('author') or 'unknown'}"
    page = source.get("url") or source.get("page")
    if page:
        line += f" ({page})"
    line += f", {license_name(source['license'])}"
    if is_web_url(source["license"]):
        line += f" ({source['license']})"
    return line + (", edited" if source.get("edited") else "")


def edited_source(source):
    """What a clip edited from this one still owes its author. There is
    no "url": the link leads to the original, so a shared board must not
    offer it as a way to rebuild the edit."""
    if short_credit(source) is None:
        return None
    kept = {key: source[key] for key in CREDIT_KEYS if source.get(key)}
    page = source.get("url") or source.get("page")
    if page:
        kept["page"] = page
    kept["edited"] = True
    return kept


def _open(url, key=None):
    request = urllib.request.Request(url, headers={"User-Agent": f"soundboard/{APP_VERSION}"})
    if key:
        # Unredirected, so a redirect cannot carry the key to another host.
        request.add_unredirected_header("Authorization", f"Token {key}")
    try:
        return urllib.request.urlopen(request, timeout=TIMEOUT_S)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise FreesoundError("Freesound didn't accept the API key. Check it with Change key.")
        if e.code == 429:
            raise FreesoundError("Freesound's request limit for this key is used up. Try again later.")
        raise FreesoundError(f"Freesound answered with an error ({e.code}).")
    except OSError as e:
        raise FreesoundError(f"Can't reach Freesound ({getattr(e, 'reason', e)}).")


def _clean_result(item):
    """One search result, or None when it has no page to download from
    or no licence to show: a sound that can't be credited isn't offered."""
    if not isinstance(item, dict) or not is_web_url(item.get("url")) or not item.get("license"):
        return None
    previews = item.get("previews")
    previews = previews if isinstance(previews, dict) else {}
    preview = previews.get("preview-lq-mp3") or previews.get("preview-hq-mp3")
    duration = item.get("duration")
    return {
        "title": clip_title(str(item.get("name") or "Untitled")),
        "author": str(item.get("username") or "unknown"),
        "license": str(item["license"]),
        "url": item["url"],
        "preview": preview if is_web_url(preview) else None,
        "duration": float(duration) if isinstance(duration, (int, float)) else None,
    }


def search(query, key, page=1):
    """One page of results as (results, total, has_more). Blocks; raises
    FreesoundError."""
    params = urllib.parse.urlencode(
        {"query": query, "fields": FIELDS, "page": page, "page_size": PAGE_SIZE})
    try:
        with _open(f"{SEARCH_URL}?{params}", key) as response:
            data = json.load(response)
        found = [_clean_result(item) for item in data["results"]]
        return [r for r in found if r], int(data.get("count") or 0), bool(data.get("next"))
    except FreesoundError:
        raise
    except OSError as e:
        raise FreesoundError(f"The connection to Freesound was lost ({e}).")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise FreesoundError("Freesound sent an answer Soundboard can't read.")


def load_preview(url):
    """(data, samplerate) for a result's preview, its first few minutes
    at most. Blocks."""
    import soundfile as sf

    with _open(url) as response:
        raw = response.read(PREVIEW_BYTES)
    return sf.read(io.BytesIO(raw), dtype="float32", always_2d=True)
