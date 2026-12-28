#!/usr/bin/env python3
"""SEO MCP tools: page audit, site audit, CWV, schema validation, content analysis, GEO/AEO, GSC, opportunities.

All tools use free APIs (PageSpeed Insights, GSC) or stdlib HTTP (urllib).
No paid APIs (DataForSEO) and no heavy dependencies (Playwright).
"""

from __future__ import annotations

import base64
import hashlib
import html.parser
import http.client
import ipaddress
import json
import os
import re
import ssl
import textwrap
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from datetime import date, timedelta
from typing import Any

from aizee_mcp._compat import FastMCP  # pyright: ignore[reportMissingImports]

from .common import _MAX_INPUT_LENGTH, truncate, validate_query

# --- Constants -------------------------------------------------------------

_USER_AGENT = "aizee-seo-bot/1.0 (+https://github.com/aizee)"
_TIMEOUT = 15  # seconds
# B8: Lowered from 2000 to 500 to prevent OOM when accumulating per-page
# results in memory. Each page result includes parsed HTML metadata, issues,
# and link lists - at 2000 pages this could consume hundreds of MB.
_MAX_PAGES = 500
_MAX_CONTENT_LENGTH = 2_000_000  # 2MB HTML limit (Googlebot's limit)
# B8: Abort the site crawl if the process RSS exceeds this threshold (512MB)
# to prevent out-of-memory when accumulating results from many pages.
_MAX_CRAWL_RSS_BYTES = 512 * 1024 * 1024

_CWV_THRESHOLDS: dict[str, dict[str, float]] = {
    "lcp": {"good": 2.5, "poor": 4.0},
    "inp": {"good": 200.0, "poor": 500.0},
    "cls": {"good": 0.1, "poor": 0.25},
    "ttfb": {"good": 800.0, "poor": 1800.0},
    "fcp": {"good": 1.8, "poor": 3.0},
}

_ACTIVE_SCHEMA_TYPES = {
    "Organization", "WebSite", "Article", "Product", "BreadcrumbList",
    "LocalBusiness", "Event", "Person", "JobPosting", "Course",
    "Review", "AggregateRating", "VideoObject", "ImageObject",
    "DiscussionForumPosting", "ProductGroup", "Offer",
}

_DEPRECATED_SCHEMA_TYPES = {
    "HowTo", "SpecialAnnouncement", "CourseInfo", "EstimatedSalary",
    "LearningVideo", "ClaimReview", "VehicleListing", "PracticeProblem",
    "FAQPage",  # retired May 2026 for rich results
}

_AI_CRAWLERS = {
    "GPTBot", "ChatGPT-User", "OpenAI-SearchBot", "ClaudeBot",
    "PerplexityBot", "Google-Extended", "Google-Agent", "CCBot", "GrokBot",
}

_SEVERITY_PENALTY: dict[str, int] = {"CRITICAL": -8, "WARNING": -3, "INFO": -1}

# Maps issue_type IDs from the registry to legacy category labels.
_ISSUE_TYPE_TO_CATEGORY: dict[str, str] = {
    "missing-title": "Core",
    "title-too-long": "Core",
    "title-too-short": "Core",
    "missing-meta-description": "Core",
    "meta-description-too-long": "Core",
    "meta-description-too-short": "Core",
    "missing-h1": "Core",
    "multiple-h1": "Core",
    "heading-order-skip": "Core",
    "missing-canonical": "Core",
    "canonical-mismatch": "Core",
    "noindex-page": "Core",
    "blocked-page": "Core",
    "server-error": "Core",
    "broken-page": "Core",
    "broken-internal-link": "Core",
    "thin-content": "Content",
    "images-missing-alt": "Images",
    "images-missing-dims": "Images",
    "og-title-missing": "Social",
    "og-desc-missing": "Social",
    "slow-response": "Performance",
    "deep-page": "Architecture",
    "missing-structured-data": "Schema",
    "missing-hreflang": "International",
    "duplicate-title": "Core",
    "duplicate-meta-description": "Core",
    "duplicate-content": "Content",
    "redirect-chain": "Core",
    "redirect-loop": "Core",
    "orphan-page": "Architecture",
}

_ALLOWED_SCHEMES = {"http", "https"}
_BLOCKED_SCHEMES = {"javascript", "data", "file", "ftp", "mailto"}
_CWV_STRATEGIES = {"mobile", "desktop"}
_TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid", "ref"}

# Pre-compiled regexes for _strip_html (performance: avoid re-compilation on every call)
_CDATA_RE = re.compile(r"<!\[CDATA\[.*?\]\]>", re.DOTALL)
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_SCRIPT_RE = re.compile(r"<script[^>]*>.*?</script>", re.DOTALL | re.IGNORECASE)
_STYLE_RE = re.compile(r"<style[^>]*>.*?</style>", re.DOTALL | re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_CHARSET_RE = re.compile(r"charset=([\w\-]+)", re.IGNORECASE)

# --- URL validation --------------------------------------------------------


def _is_private_ip(host: str) -> bool:
    """Check if host is a private/loopback/link-local/reserved IP address."""
    if not host:
        return False
    # Strip brackets from IPv6 addresses if present
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    # Strip port for IPv4 (e.g. "127.0.0.1:8080" -> "127.0.0.1")
    # For IPv6, urlparse.hostname() already strips brackets and port
    if host.count(":") == 1:  # IPv4:port
        host = host.split(":")[0]
    # Check for localhost by name
    if host.lower() in ("localhost",):
        return True
    try:
        ip = ipaddress.ip_address(host)
        # Block 0.0.0.0 (unspecified) + all private/reserved ranges
        if ip.is_unspecified:
            return True
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast
    except ValueError:
        # Not an IP address (it's a domain) - check DNS resolution for rebinding
        return _resolves_to_private_ip(host)


def _resolves_to_private_ip(host: str) -> bool:
    """Check if a hostname resolves to a private IP address (DNS rebinding protection)."""
    import socket
    try:
        addrinfo = socket.getaddrinfo(host, None)
        for _, _, _, _, sockaddr in addrinfo:
            ip_str: str = str(sockaddr[0])
            # Handle IPv4-mapped IPv6 addresses
            if ip_str.startswith("::ffff:"):
                ip_str = ip_str[7:]
            try:
                ip = ipaddress.ip_address(ip_str)
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified:
                    return True
            except ValueError:
                continue
    except (socket.gaierror, OSError):
        # DNS resolution failed - fail closed: refuse the fetch rather than
        # letting it proceed to an unvalidated (possibly rebound) target.
        return True
    return False


class _SsrfSafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Redirect handler that validates each redirect target against SSRF rules."""

    def redirect_request(  # type: ignore[no-untyped-def]
        self, req, fp, code, msg, hdrs, newurl, method=None,
    ):
        # Resolve relative redirect URLs against the original request URL
        absolute_url = urllib.parse.urljoin(req.full_url, newurl)
        # Validate redirect target - block redirects to private/internal IPs.
        # Must RAISE (not return None): urllib only aborts the redirect on
        # exception; a None return is version-dependent and unreliable.
        if _validate_url(absolute_url) is not None:
            raise urllib.error.HTTPError(
                req.full_url, code,
                f"Redirect to {absolute_url!r} blocked by SSRF guard",
                hdrs, fp,
            )
        return super().redirect_request(req, fp, code, msg, hdrs, absolute_url)


def _validate_url(url: str) -> str | None:
    """Return error JSON if URL is invalid, None if valid. Blocks SSRF targets."""
    if not isinstance(url, str) or not url or len(url) > _MAX_INPUT_LENGTH:
        return json.dumps({"ok": False, "error": "Invalid URL"})
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme in _BLOCKED_SCHEMES:
        return json.dumps({"ok": False, "error": f"URL scheme '{parsed.scheme}' is not allowed"})
    if parsed.scheme not in _ALLOWED_SCHEMES:
        return json.dumps({"ok": False, "error": "URL must use http or https"})
    if not parsed.netloc:
        return json.dumps({"ok": False, "error": "URL must have a domain"})
    # Reject credentialed URLs (user:pass@host) - credentials leak into logs.
    if parsed.username or parsed.password:
        return json.dumps({"ok": False, "error": "URLs with embedded credentials are not allowed"})
    # SSRF protection: block private/loopback/link-local IP ranges
    if _is_private_ip(parsed.hostname or ""):
        return json.dumps({"ok": False, "error": "Private/internal IP addresses are not allowed"})
    return None


_GSC_READONLY_SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
_GSC_DIMENSIONS = {
    "date", "hour", "country", "device", "page", "query", "searchAppearance", "brandedClassification",
}


def _b64url_json(data: dict[str, Any]) -> str:
    raw = json.dumps(data, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _validate_gsc_site_url(site_url: str) -> str | None:
    """Validate a Search Console property (URL-prefix or sc-domain)."""
    if re.fullmatch(r"sc-domain:[A-Za-z0-9.-]+\.[A-Za-z]{2,}", site_url or ""):
        return None
    return _validate_url(site_url)


def _gsc_credentials_error() -> dict[str, Any]:
    return {
        "ok": False,
        "error": "Google Search Console credentials are not configured",
        "instructions": textwrap.dedent("""\
            1. Create/select a Google Cloud project and enable the Search Console API (the service account is exchanged for an OAuth2 access token).
            2. Create a service account and download its JSON key.
            3. Add the service-account email as a user on the Search Console property.
            4. Set AIZEE_GSC_CREDENTIALS (or GOOGLE_APPLICATION_CREDENTIALS) to the JSON file path.
            Never commit the JSON key or paste it into chat/logs.
        """),
    }


def _gsc_access_token() -> tuple[str | None, dict[str, Any] | None]:
    """Mint a short-lived OAuth access token from a service-account JSON key."""
    path = os.environ.get("AIZEE_GSC_CREDENTIALS") or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if not path:
        return None, _gsc_credentials_error()
    try:
        with open(path, encoding="utf-8") as fh:
            key_data = json.load(fh)
        client_email = str(key_data["client_email"])
        private_key_pem = str(key_data["private_key"])
        token_uri = str(key_data.get("token_uri") or "https://oauth2.googleapis.com/token")
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        return None, {"ok": False, "error": "Invalid Google service-account credential file"}
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, rsa

        now = int(time.time())
        header = _b64url_json({"alg": "RS256", "typ": "JWT"})
        claims = _b64url_json({
            "iss": client_email,
            "scope": _GSC_READONLY_SCOPE,
            "aud": token_uri,
            "iat": now,
            "exp": now + 3600,
        })
        signing_input = f"{header}.{claims}".encode("ascii")
        loaded_key = serialization.load_pem_private_key(private_key_pem.encode("utf-8"), password=None)
        if not isinstance(loaded_key, rsa.RSAPrivateKey):
            raise ValueError("Google service-account key must be RSA")
        signature = loaded_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
        assertion = signing_input.decode("ascii") + "." + base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")
    except (ValueError, TypeError, ImportError):
        return None, {"ok": False, "error": "Could not sign Google service-account JWT"}

    body = urllib.parse.urlencode({
        "grant_type": "urn:ietf:params:oauth:grant-type-jwt-bearer",
        "assertion": assertion,
    }).encode("utf-8")
    req = urllib.request.Request(token_uri, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20, context=ssl.create_default_context()) as resp:
            token_data = json.loads(resp.read().decode("utf-8"))
        token = token_data.get("access_token")
        if isinstance(token, str) and token:
            return token, None
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, json.JSONDecodeError):
        pass
    return None, {"ok": False, "error": "Google OAuth token exchange failed"}


def _google_api_json(method: str, url: str, token: str, payload: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str | None]:
    """Call a Google JSON API without logging credentials; return (data, error)."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json", "User-Agent": _USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30, context=ssl.create_default_context()) as resp:
            parsed = json.loads(resp.read().decode("utf-8"))
            return (parsed if isinstance(parsed, dict) else {}), None
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
        except OSError:
            detail = ""
        return None, f"Google API HTTP {exc.code}: {detail}"
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return None, f"Google API request failed: {exc!s}"


def _gsc_site_path(site_url: str) -> str:
    return urllib.parse.quote(site_url, safe="")


def _normalize_gsc_rows(rows: list[dict[str, Any]], dimensions: list[str]) -> list[dict[str, Any]]:
    """Expose GSC dimension keys as stable named fields for downstream analysis."""
    normalized: list[dict[str, Any]] = []
    for row in rows:
        keys = row.get("keys", [])
        item = dict(row)
        if isinstance(keys, list):
            for dim, value in zip(dimensions, keys, strict=False):
                item[dim] = value
        normalized.append(item)
    return normalized


def _normalize_url(url: str) -> str:
    """Normalize URL by stripping tracking parameters and fragment."""
    parsed = urllib.parse.urlparse(url)
    if parsed.query:
        params = urllib.parse.parse_qs(parsed.query, keep_blank_values=False)
        filtered = {k: v for k, v in params.items() if k.lower() not in _TRACKING_PARAMS}
        new_query = urllib.parse.urlencode(filtered, doseq=True)
        parsed = parsed._replace(query=new_query)
    return urllib.parse.urlunparse(parsed._replace(fragment=""))


# Cached SSRF-safe opener (built once, reused across fetches)
_SEO_OPENER: urllib.request.OpenerDirector | None = None


def _get_opener() -> urllib.request.OpenerDirector:
    """Return cached SSRF-safe opener (built once for performance)."""
    global _SEO_OPENER
    if _SEO_OPENER is None:
        ctx = ssl.create_default_context()
        _SEO_OPENER = urllib.request.build_opener(_SsrfSafeRedirectHandler, urllib.request.HTTPSHandler(context=ctx))
    return _SEO_OPENER


def _fetch(url: str) -> tuple[int | None, str, dict[str, str]]:
    """Fetch URL content. Returns (status_code, body, headers). On error returns (None, "", {})."""
    err = _validate_url(url)
    if err:
        return None, "", {}
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT, "Accept": "text/html"})
    try:
        with _get_opener().open(req, timeout=_TIMEOUT) as resp:
            content_type = resp.headers.get("Content-Type", "")
            if "text/html" not in content_type and "application/xhtml" not in content_type:
                return resp.status, "", dict(resp.headers)
            # Parse charset from Content-Type (default utf-8)
            charset = "utf-8"
            ct_match = _CHARSET_RE.search(content_type)
            if ct_match:
                charset = ct_match.group(1)
            body = resp.read(_MAX_CONTENT_LENGTH).decode(charset, errors="replace")
            return resp.status, body, dict(resp.headers)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, LookupError):
        # LookupError covers unknown charset encoding; HTTPError for blocked redirects
        return None, "", {}
    except http.client.HTTPException:
        # IncompleteRead/BadStatusLine/RemoteDisconnected are not OSError
        # subclasses - a malformed response must not crash the tool.
        return None, "", {}


# --- HTML parser -----------------------------------------------------------


class _SeoHtmlParser(html.parser.HTMLParser):
    """Minimal HTML parser extracting SEO-relevant elements."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title: str = ""
        self.meta: dict[str, str] = {}
        self.h1s: list[str] = []
        self.h2s: list[str] = []
        self.h3s: list[str] = []
        self.links: list[dict[str, str]] = []
        self.images: list[dict[str, str]] = []
        self.canonical: str = ""
        self.json_ld: list[str] = []
        self.og_tags: dict[str, str] = {}
        self._in_title = False
        self._in_script = False
        self._script_type = ""
        self._script_content: list[str] = []
        self._tag_stack: list[str] = []
        self._in_a = False
        self._current_link_href = ""
        self._current_link_text: list[str] = []
        self.heading_order: list[int] = []  # document-order heading levels
        self.has_hreflang = False

    @property
    def _current_tag(self) -> str:
        """Current tag is the top of the stack (handles nesting correctly)."""
        return self._tag_stack[-1] if self._tag_stack else ""

    def _handle_meta_tag(self, attr_dict: dict[str, str]) -> None:
        name = attr_dict.get("name", "").lower()
        prop = attr_dict.get("property", "").lower()
        content = attr_dict.get("content", "")
        if name and content:
            self.meta[name] = content
        if prop and content:
            self.og_tags[prop] = content

    def _handle_link_tag(self, attr_dict: dict[str, str]) -> None:
        rel = attr_dict.get("rel", "").lower()
        href = attr_dict.get("href", "")
        if rel == "canonical" and href:
            self.canonical = href
        if rel == "alternate" and attr_dict.get("hreflang"):
            self.has_hreflang = True

    def _handle_img_tag(self, attr_dict: dict[str, str]) -> None:
        self.images.append({
            "src": attr_dict.get("src", ""),
            "alt": attr_dict.get("alt", ""),
            "width": attr_dict.get("width", ""),
            "height": attr_dict.get("height", ""),
        })

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_dict = {k: (v or "") for k, v in attrs}
        self._tag_stack.append(tag)
        if tag in ("h1", "h2", "h3"):
            self.heading_order.append(int(tag[1]))
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            self._handle_meta_tag(attr_dict)
        elif tag == "link":
            self._handle_link_tag(attr_dict)
        elif tag == "a":
            self._in_a = True
            self._current_link_href = attr_dict.get("href", "")
            self._current_link_text = []
        elif tag == "img":
            self._handle_img_tag(attr_dict)
        elif tag == "script":
            self._in_script = True
            self._script_type = attr_dict.get("type", "")

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "a" and self._in_a:
            self.links.append({
                "href": self._current_link_href,
                "text": "".join(self._current_link_text).strip(),
            })
            self._in_a = False
            self._current_link_href = ""
            self._current_link_text = []
        elif tag == "script" and self._in_script:
            content = "".join(self._script_content)
            if self._script_type == "application/ld+json" and content.strip():
                self.json_ld.append(content.strip())
            self._in_script = False
            self._script_type = ""
            self._script_content = []
        # Pop tag from stack (handles nested identical tags correctly)
        if self._tag_stack and tag in self._tag_stack:
            # Pop until we find the matching tag (handles malformed nesting)
            while self._tag_stack:  # pragma: no branch - tag is guaranteed in stack
                popped = self._tag_stack.pop()
                if popped == tag:
                    break

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif self._in_script:
            self._script_content.append(data)
        elif self._in_a:
            self._current_link_text.append(data)
        elif self._current_tag in ("h1", "h2", "h3"):
            text = data.strip()
            if text:
                if self._current_tag == "h1":
                    self.h1s.append(text)
                elif self._current_tag == "h2":
                    self.h2s.append(text)
                else:
                    self.h3s.append(text)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # Self-closing tag - process but don't push to stack
        attr_dict = {k: (v or "") for k, v in attrs}
        if tag == "meta":
            self._handle_meta_tag(attr_dict)
        elif tag == "link":
            self._handle_link_tag(attr_dict)
        elif tag == "img":
            self._handle_img_tag(attr_dict)
        # Don't push to stack - self-closing tags have no content


def _parse_html(body: str) -> _SeoHtmlParser:
    parser = _SeoHtmlParser()
    try:
        parser.feed(body)
    except Exception:  # Malformed HTML is common; return partial results
        pass
    finally:
        parser.close()
    return parser


# --- Text helpers ----------------------------------------------------------


def _strip_html(body: str) -> str:
    """Strip HTML tags, scripts, styles, CDATA, comments. Return visible text."""
    body = _CDATA_RE.sub("", body)
    body = _COMMENT_RE.sub("", body)
    body = _SCRIPT_RE.sub("", body)
    body = _STYLE_RE.sub("", body)
    body = _TAG_RE.sub(" ", body)
    body = _WHITESPACE_RE.sub(" ", body)
    return body.strip()


def _word_count(text: str) -> int:
    return len(text.split()) if text else 0


def _flesch_reading_ease(text: str) -> float:
    """Approximate Flesch Reading Ease score (0-100)."""
    if not text:
        return 0.0
    words = text.split()
    n_words = len(words)
    if n_words == 0:
        return 0.0
    sentences = re.split(r"[.!?]+", text)
    n_sentences = max(1, len([s for s in sentences if s.strip()]))
    syllables = sum(_count_syllables(w) for w in words)
    return max(0.0, min(100.0, 206.835 - 1.015 * (n_words / n_sentences) - 84.6 * (syllables / n_words)))


def _count_syllables(word: str) -> int:
    word = word.lower().strip()
    if not word or not word.isalpha():
        return 0  # Numbers and symbols have 0 syllables
    count = len(re.findall(r"[aeiouy]+", word))
    if word.endswith("e") and count > 1:
        count -= 1
    # Words with no vowel matches (e.g. "fly", "my", "crypt") still have 1 syllable
    return max(1, count)


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# --- Issue helpers ---------------------------------------------------------


def _issue(severity: str, category: str, rule_id: str, message: str, fix: str = "") -> dict[str, str]:
    return {"severity": severity, "category": category, "rule_id": rule_id, "message": message, "fix": fix}


def _parser_to_page_data(parser: _SeoHtmlParser, body: str, url: str, status_code: int = 200) -> Any:
    """Convert a _SeoHtmlParser result to a PageData for the new reporters module."""
    from aizee_mcp.tools.seo_page_reporters import PageData

    text = _strip_html(body)
    wc = _word_count(text)
    ch = _content_hash(text)
    no_alt = [img for img in parser.images if not img.get("alt")]
    no_dims = [img for img in parser.images if not img.get("width") or not img.get("height")]
    robots_meta = parser.meta.get("robots", "").lower()

    return PageData(
        url=url,
        status_code=status_code,
        is_html=True,
        title=parser.title.strip() if parser.title else None,
        meta_description=parser.meta.get("description", "") or None,
        canonical_url=parser.canonical or None,
        h1_count=len(parser.h1s),
        heading_order=list(parser.heading_order),
        is_indexable="noindex" not in robots_meta,
        robots_meta=robots_meta or None,
        word_count=wc,
        content_hash=ch,
        images_missing_alt=len(no_alt),
        images_missing_dims=len(no_dims),
        og_title=parser.og_tags.get("og:title") or None,
        og_description=parser.og_tags.get("og:description") or None,
        has_structured_data=bool(parser.json_ld),
        has_hreflang=parser.has_hreflang,
    )


def _compute_health_score(issues: list[dict[str, str]]) -> int:
    score = 100
    for issue in issues:
        penalty = _SEVERITY_PENALTY.get(issue.get("severity", "INFO"), -1)
        score += penalty
    return max(0, min(100, score))


def _cwv_status(metric: str, value: float | None) -> str:
    if value is None:
        return "UNKNOWN"
    thresholds = _CWV_THRESHOLDS.get(metric, {})
    good = thresholds.get("good")
    poor = thresholds.get("poor")
    if good is None and poor is None:
        return "UNKNOWN"
    if good is not None and value <= good:
        return "GOOD"
    if poor is not None and value > poor:
        return "POOR"
    return "NEEDS_IMPROVEMENT"


# --- Page audit ------------------------------------------------------------


def _audit_page_issues(parser: _SeoHtmlParser, body: str, url: str) -> list[dict[str, str]]:
    """Audit a parsed page for SEO issues.

    Uses the new :mod:`aizee_mcp.tools.seo_page_reporters` module
    (ported from open-seo) for structured issue detection, then
    converts the enriched issues back to the legacy dict format for
    backward compatibility with existing tool consumers.
    """
    from aizee_mcp.tools.seo_page_reporters import run_page_reporters

    page_data = _parser_to_page_data(parser, body, url)
    enriched_issues = run_page_reporters(page_data)

    # Convert enriched issues (with registry metadata) back to legacy format
    issues: list[dict[str, str]] = []
    for ei in enriched_issues:
        severity = ei.get("severity", "info").upper()
        issue_type = ei.get("issue_type", "")
        title = ei.get("title", issue_type)
        how_to_fix = ei.get("how_to_fix", "")
        # Map issue_type to legacy category
        category = _ISSUE_TYPE_TO_CATEGORY.get(issue_type, "Core")
        issues.append(_issue(severity, category, issue_type, title, how_to_fix))

    # Preserve legacy checks not yet in the registry
    # Open Graph checks
    if not parser.og_tags.get("og:title"):
        issues.append(_issue("INFO", "Social", "og-title-missing", "og:title tag missing", "Add og:title for social sharing"))
    if not parser.og_tags.get("og:description"):
        issues.append(_issue("INFO", "Social", "og-desc-missing", "og:description tag missing", "Add og:description for social sharing"))

    # Viewport (mobile-friendly)
    if not parser.meta.get("viewport"):
        issues.append(_issue("WARNING", "Mobile", "viewport-missing", "Viewport meta tag missing", "Add viewport meta for mobile-friendliness"))

    # Robots directives (nofollow)
    robots_meta = parser.meta.get("robots", "").lower()
    if "nofollow" in robots_meta:
        issues.append(_issue("WARNING", "Core", "nofollow", "Robots meta contains nofollow directive", "Remove nofollow if links on this page should be followed"))

    return issues


# --- Tool registration -----------------------------------------------------


def register_seo_tools(mcp: FastMCP) -> None:
    """Register SEO-related MCP tools."""

    @mcp.tool()
    def seo_audit_page(url: str) -> str:
        """Audit a single page for SEO issues (meta, headings, schema, canonical, images, content)."""
        err = _validate_url(url)
        if err:
            return err
        status, body, _ = _fetch(url)
        if status is None:
            return json.dumps({"ok": False, "error": f"Failed to fetch {url}"}, indent=2)
        if not body:
            return json.dumps({"ok": False, "error": "No HTML content returned", "status": status}, indent=2)
        parser = _parse_html(body)
        issues = _audit_page_issues(parser, body, url)
        score = _compute_health_score(issues)
        text = _strip_html(body)
        result: dict[str, Any] = {
            "ok": True,
            "url": url,
            "status": status,
            "score": score,
            "title": truncate(parser.title.strip(), 100),
            "description": truncate(parser.meta.get("description", ""), 200),
            "canonical": parser.canonical,
            "h1_count": len(parser.h1s),
            "h1s": parser.h1s[:5],
            "h2_count": len(parser.h2s),
            "word_count": _word_count(text),
            "content_hash": _content_hash(text[:5000]),
            "image_count": len(parser.images),
            "link_count": len(parser.links),
            "json_ld_count": len(parser.json_ld),
            "og_tags": {k: truncate(v, 100) for k, v in list(parser.og_tags.items())[:6]},
            "issues": issues,
            "issue_count": len(issues),
        }
        return json.dumps(result, indent=2)

    @mcp.tool()
    def seo_audit_site(start_url: str, max_pages: int = 100) -> str:
        """Crawl and audit a website (up to max_pages). Returns aggregate health score + per-page issues."""
        err = _validate_url(start_url)
        if err:
            return err
        try:
            max_pages = max(1, min(int(max_pages), _MAX_PAGES))
        except (TypeError, ValueError):
            max_pages = 100
        parsed = urllib.parse.urlparse(start_url)
        base_domain = parsed.netloc
        visited: set[str] = set()
        queue: deque[str] = deque([start_url])
        all_issues: list[dict[str, str]] = []
        page_results: list[dict[str, Any]] = []
        skipped_pages = 0
        # Total time budget: 500 pages x 15s worst case would hold a server
        # thread for hours on slow targets. Cap the whole crawl at 10 min.
        import time as _time
        deadline = _time.monotonic() + 600.0
        # B8 baseline: measure RSS growth attributable to the crawl, not the
        # host process' absolute RSS (the MCP server/pytest host may already
        # exceed the limit before the first page is fetched).
        baseline_rss = 0
        try:
            import psutil

            baseline_rss = psutil.Process().memory_info().rss
        except ImportError:  # aizee-scan: ignore A10-SWALLOW — psutil optional — memory guard disabled
            pass  # psutil not available - memory guard disabled.

        while queue and len(visited) < max_pages:
            if _time.monotonic() > deadline:
                break
            # B8: Memory guard - abort crawl if it grows process RSS beyond
            # the threshold relative to the pre-crawl baseline.
            try:
                import psutil

                rss = psutil.Process().memory_info().rss
                if baseline_rss and rss - baseline_rss > _MAX_CRAWL_RSS_BYTES:
                    return json.dumps({
                        "ok": False,
                        "error": (
                            f"Crawl aborted: memory limit {_MAX_CRAWL_RSS_BYTES} bytes "
                            f"exceeded (crawl added RSS={rss - baseline_rss} bytes). "
                            "Lower max_pages or increase server RAM."
                        ),
                        "pages_crawled": len(visited),
                        "partial_results": page_results[:50],
                    }, indent=2)
            except ImportError:  # aizee-scan: ignore A10-SWALLOW — psutil optional — skip memory check
                pass  # psutil not available - skip memory check gracefully.
            current = queue.popleft()
            normalized = _normalize_url(current)
            if normalized in visited:
                continue
            visited.add(normalized)
            try:
                status, body, _ = _fetch(normalized)
            except Exception:
                skipped_pages += 1
                continue
            if status is None or not body:
                continue
            try:
                parser = _parse_html(body)
                issues = _audit_page_issues(parser, body, normalized)
            except Exception:
                # One bad page must not abort the whole crawl.
                skipped_pages += 1
                continue
            all_issues.extend(issues)
            page_results.append({
                "url": normalized,
                "status": status,
                "score": _compute_health_score(issues),
                "title": truncate(parser.title.strip(), 80),
                "issue_count": len(issues),
            })
            # Enqueue same-domain links
            for link in parser.links:
                href = link.get("href", "")
                href_lower = href.lower()
                if not href or href_lower.startswith("#") or href_lower.startswith("mailto:") or href_lower.startswith("javascript:") or href_lower.startswith("tel:"):
                    continue
                absolute = urllib.parse.urljoin(normalized, href)
                link_parsed = urllib.parse.urlparse(absolute)
                if link_parsed.netloc == base_domain:
                    norm_link = _normalize_url(absolute)
                    if norm_link not in visited:
                        queue.append(norm_link)
            if len(queue) > max_pages * 2:
                queue = deque(list(queue)[:max_pages])

        overall_score = _compute_health_score(all_issues)
        critical = sum(1 for i in all_issues if i["severity"] == "CRITICAL")
        warnings = sum(1 for i in all_issues if i["severity"] == "WARNING")
        info = sum(1 for i in all_issues if i["severity"] == "INFO")
        result: dict[str, Any] = {
            "ok": True,
            "start_url": start_url,
            "pages_crawled": len(visited),
            "pages_skipped": skipped_pages,
            "overall_score": overall_score,
            "total_issues": len(all_issues),
            "critical": critical,
            "warnings": warnings,
            "info": info,
            "pages": page_results[:50],
        }
        return json.dumps(result, indent=2)

    @mcp.tool()
    def seo_check_cwv(url: str, strategy: str = "mobile") -> str:
        """Check Core Web Vitals via Google PageSpeed Insights API (free, no key required)."""
        err = _validate_url(url)
        if err:
            return err
        if strategy not in _CWV_STRATEGIES:
            return json.dumps({"ok": False, "error": "strategy must be 'mobile' or 'desktop'"})
        api_url = (
            f"https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
            f"?url={urllib.parse.quote(url, safe='')}"
            f"&category=PERFORMANCE&strategy={strategy}"
        )
        ctx = ssl.create_default_context()
        req = urllib.request.Request(api_url, headers={"User-Agent": _USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=30, context=ctx) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            return json.dumps({"ok": False, "error": f"PageSpeed API request failed: {exc!s}"}, indent=2)

        if not data.get("lighthouseResult"):
            return json.dumps({"ok": False, "error": "PageSpeed API returned no lighthouseResult (invalid URL or API error)"}, indent=2)
        audits = data.get("lighthouseResult", {}).get("audits", {})
        metrics: dict[str, Any] = {}
        for metric_key, audit_key in [("lcp", "largest-contentful-paint"), ("cls", "cumulative-layout-shift"), ("fcp", "first-contentful-paint"), ("ttfb", "server-response-time")]:
            audit = audits.get(audit_key, {})
            value = audit.get("numericValue")
            if value is not None:
                if metric_key in ("lcp", "fcp"):
                    value = round(value / 1000, 2)  # ms -> s
                elif metric_key == "ttfb":
                    value = int(round(value, 0))  # ms as int
                else:
                    value = round(value, 3)
            metrics[metric_key] = {"value": value, "status": _cwv_status(metric_key, value)}

        # INP from CrUX if available
        crux = data.get("loadingExperience", {}).get("metrics", {})
        inp_data = crux.get("INTERACTION_TO_NEXT_PAINT", {})
        inp_value = None
        if inp_data:
            percentile = inp_data.get("percentile", 0)
            inp_value = int(round(percentile, 0))
        metrics["inp"] = {"value": inp_value, "status": _cwv_status("inp", inp_value)}

        # all() over zero measured metrics is True - require at least one.
        measured = [m for m in metrics.values() if m["value"] is not None]
        overall_good = bool(measured) and all(m["status"] == "GOOD" for m in measured)
        result: dict[str, Any] = {
            "ok": True,
            "url": url,
            "strategy": strategy,
            "metrics": metrics,
            "all_good": overall_good,
            "note": "INP replaced FID in March 2024. FID is no longer a metric.",
        }
        return json.dumps(result, indent=2)

    @mcp.tool()
    def seo_validate_schema(url: str) -> str:
        """Extract and validate JSON-LD structured data from a page."""
        err = _validate_url(url)
        if err:
            return err
        status, body, _ = _fetch(url)
        if status is None or not body:
            return json.dumps({"ok": False, "error": f"Failed to fetch {url}"}, indent=2)
        parser = _parse_html(body)
        schemas: list[dict[str, Any]] = []
        for raw in parser.json_ld:
            try:
                parsed_json = json.loads(raw)
                if isinstance(parsed_json, list):
                    for item in parsed_json:
                        schemas.append(_classify_schema(item))
                else:
                    schemas.append(_classify_schema(parsed_json))
            except json.JSONDecodeError:
                schemas.append({"type": "INVALID_JSON", "status": "ERROR", "raw": truncate(raw, 200)})

        active_count = sum(1 for s in schemas if s.get("status") == "ACTIVE")
        deprecated_count = sum(1 for s in schemas if s.get("status") == "DEPRECATED")
        result: dict[str, Any] = {
            "ok": True,
            "url": url,
            "schema_count": len(schemas),
            "active": active_count,
            "deprecated": deprecated_count,
            "schemas": schemas,
            "note": "FAQPage retired May 2026 for rich results. HowTo deprecated Sept 2023.",
        }
        return json.dumps(result, indent=2)

    @mcp.tool()
    def seo_analyze_content(url: str) -> str:
        """Analyze page content for E-E-A-T signals, readability, word count, and citability."""
        err = _validate_url(url)
        if err:
            return err
        status, body, _ = _fetch(url)
        if status is None or not body:
            return json.dumps({"ok": False, "error": f"Failed to fetch {url}"}, indent=2)
        parser = _parse_html(body)
        text = _strip_html(body)
        wc = _word_count(text)
        flesch = round(_flesch_reading_ease(text), 1)

        # Citability: check for question-based headings
        question_headings = [h for h in parser.h2s + parser.h3s if h.endswith("?")]
        # Short paragraphs heuristic (split by sentence boundaries since _strip_html collapses whitespace)
        sentences = [s.strip() for s in re.split(r"[.!?]+", text) if s.strip()]
        # Group sentences into paragraphs of ~3 sentences each (heuristic)
        paragraphs: list[str] = []
        for i in range(0, len(sentences), 3):
            para = " ".join(sentences[i:i + 3])
            if para:  # pragma: no branch - slice over range(0, len, 3) is never empty
                paragraphs.append(para)
        if not paragraphs and text:
            paragraphs = [text]
        short_paragraphs = sum(1 for p in paragraphs if len(p.split()) <= 80)
        # Author/date signals
        has_author = bool(parser.og_tags.get("article:author") or "author" in parser.meta)
        has_date = bool(parser.og_tags.get("article:published_time") or "date" in text.lower()[:500])

        issues: list[dict[str, str]] = []
        if wc < 300:
            issues.append(_issue("WARNING", "Content", "thin-content", f"Low word count ({wc})", "Expand to 300+ words"))
        if flesch < 30 or flesch > 90:
            issues.append(_issue("INFO", "Content", "readability", f"Flesch score {flesch} (target 60-70)", "Simplify sentence structure"))
        if not question_headings:
            issues.append(_issue("INFO", "Content", "no-question-headings", "No question-based headings found", "Add question-based H2/H3 for AI citations"))
        if not has_author:
            issues.append(_issue("INFO", "E-E-A-T", "no-author", "No author signal detected", "Add author bio + credentials for E-E-A-T"))
        if not has_date:
            issues.append(_issue("INFO", "E-E-A-T", "no-date", "No publication date detected", "Add datePublished + dateModified"))

        result: dict[str, Any] = {
            "ok": True,
            "url": url,
            "word_count": wc,
            "flesch_reading_ease": flesch,
            "readability_target": "60-70",
            "question_headings": len(question_headings),
            "short_paragraphs": short_paragraphs,
            "total_paragraphs": len(paragraphs),
            "has_author_signal": has_author,
            "has_date_signal": has_date,
            "citability_score": min(100, (len(question_headings) * 20) + (20 if short_paragraphs > len(paragraphs) * 0.5 else 0) + (20 if has_author else 0) + (20 if has_date else 0) + (20 if 300 <= wc <= 2000 else 10)),
            "issues": issues,
        }
        return json.dumps(result, indent=2)

    @mcp.tool()
    def seo_check_geo(url: str) -> str:
        """Check AI Search / GEO readiness (AI crawler access, citability, semantic HTML, llms.txt)."""
        err = _validate_url(url)
        if err:
            return err
        status, body, _ = _fetch(url)
        if status is None or not body:
            return json.dumps({"ok": False, "error": f"Failed to fetch {url} or no content"}, indent=2)
        # Fetch robots.txt
        parsed_url = urllib.parse.urlparse(url)
        robots_url = f"{parsed_url.scheme}://{parsed_url.netloc}/robots.txt"
        robots_status, robots_body, _ = _fetch(robots_url)
        robots_text = robots_body if robots_status and robots_body else ""

        # Check AI crawler access
        ai_crawler_access: dict[str, bool] = {}
        for crawler in _AI_CRAWLERS:
            pattern = re.compile(rf"User-agent:\s*{re.escape(crawler)}\s*\r?\nDisallow:\s*/", re.IGNORECASE)
            ai_crawler_access[crawler] = not bool(pattern.search(robots_text))

        # Check llms.txt
        llms_url = f"{parsed_url.scheme}://{parsed_url.netloc}/llms.txt"
        llms_status, llms_body, _ = _fetch(llms_url)
        has_llms_txt = bool(llms_status and llms_body)

        # Semantic HTML check
        parser = _parse_html(body) if body else _SeoHtmlParser()
        semantic_tags = ["article", "section", "nav", "aside", "header", "footer", "main"]
        has_semantic = any(f"<{tag}" in body.lower() for tag in semantic_tags) if body else False

        # Schema drift check (basic)
        has_schema = len(parser.json_ld) > 0

        geo_score = 0
        geo_score += 30 if all(ai_crawler_access.values()) else 15
        geo_score += 20 if has_semantic else 0
        geo_score += 20 if has_schema else 0
        geo_score += 15  # llms.txt optional, partial credit
        geo_score += 15 if has_llms_txt else 0

        result: dict[str, Any] = {
            "ok": True,
            "url": url,
            "geo_score": min(100, geo_score),
            "ai_crawler_access": ai_crawler_access,
            "has_llms_txt": has_llms_txt,
            "llms_txt_note": "llms.txt is NOT a Google ranking factor (primary-source). Optional.",
            "has_semantic_html": has_semantic,
            "has_schema": has_schema,
            "recommendation": "Allow AI crawlers, use semantic HTML, add question-based headings, cite primary sources.",
        }
        return json.dumps(result, indent=2)

    @mcp.tool()
    def seo_get_gsc_data(site_url: str, days: int = 28, dimensions: str = "query,page", row_limit: int = 1000) -> str:
        """Get official Google Search Console performance data via a configured service account."""
        err = _validate_gsc_site_url(site_url)
        if err:
            return err
        days = max(1, min(int(days), 90))
        row_limit = max(1, min(int(row_limit), 25000))
        dims = [d.strip() for d in dimensions.split(",") if d.strip()]
        invalid = [d for d in dims if d not in _GSC_DIMENSIONS]
        if invalid:
            return json.dumps({"ok": False, "error": f"Unsupported GSC dimensions: {', '.join(invalid)}"}, indent=2)
        token, token_error = _gsc_access_token()
        if token_error:
            token_error.update({"site_url": site_url, "days": days})
            return json.dumps(token_error, indent=2)
        end = date.today() - timedelta(days=2)  # GSC data is delayed; avoid a partial final day.
        start = end - timedelta(days=days - 1)
        payload = {
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
            "dimensions": dims,
            "type": "web",
            "rowLimit": row_limit,
        }
        url = f"https://www.googleapis.com/webmasters/v3/sites/{_gsc_site_path(site_url)}/searchAnalytics/query"
        data, api_error = _google_api_json("POST", url, token or "", payload)
        if api_error:
            return json.dumps({"ok": False, "error": api_error, "site_url": site_url}, indent=2)
        rows = data.get("rows", []) if data else []
        if not isinstance(rows, list):
            rows = []
        normalized = _normalize_gsc_rows(rows, dims)
        result: dict[str, Any] = {
            "ok": True,
            "site_url": site_url,
            "days": days,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "dimensions": dims,
            "row_count": len(normalized),
            "rows": normalized,
            "note": "Search Analytics returns top rows, not a guaranteed complete export; data is delayed and grouped by the requested dimensions.",
        }
        return json.dumps(result, indent=2)

    @mcp.tool()
    def seo_inspect_url(inspection_url: str, site_url: str, language_code: str = "en-US") -> str:
        """Inspect a URL's indexed/indexable status through the official Search Console URL Inspection API."""
        err = _validate_url(inspection_url) or _validate_gsc_site_url(site_url)
        if err:
            return err
        token, token_error = _gsc_access_token()
        if token_error:
            return json.dumps(token_error, indent=2)
        payload = {"inspectionUrl": inspection_url, "siteUrl": site_url, "languageCode": language_code or "en-US"}
        data, api_error = _google_api_json("POST", "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect", token or "", payload)
        if api_error:
            return json.dumps({"ok": False, "error": api_error, "inspection_url": inspection_url}, indent=2)
        inspection = (data or {}).get("inspectionResult", {})
        index_status = inspection.get("indexStatusResult", {}) if isinstance(inspection, dict) else {}
        result: dict[str, Any] = {
            "ok": True,
            "inspection_url": inspection_url,
            "site_url": site_url,
            "verdict": index_status.get("verdict"),
            "coverage_state": index_status.get("coverageState"),
            "robots_txt_state": index_status.get("robotsTxtState"),
            "indexing_state": index_status.get("indexingState"),
            "last_crawl_time": index_status.get("lastCrawlTime"),
            "page_fetch_state": index_status.get("pageFetchState"),
            "google_canonical": index_status.get("googleCanonical"),
            "user_canonical": index_status.get("userCanonical"),
            "inspection_result": inspection,
            "note": "This is the status of the version currently in Google's index; the API does not live-test indexability.",
        }
        return json.dumps(result, indent=2)

    @mcp.tool()
    def seo_list_sitemaps(site_url: str) -> str:
        """List submitted sitemaps and their warnings/errors through the official Search Console API."""
        err = _validate_gsc_site_url(site_url)
        if err:
            return err
        token, token_error = _gsc_access_token()
        if token_error:
            return json.dumps(token_error, indent=2)
        url = f"https://www.googleapis.com/webmasters/v3/sites/{_gsc_site_path(site_url)}/sitemaps"
        data, api_error = _google_api_json("GET", url, token or "")
        if api_error:
            return json.dumps({"ok": False, "error": api_error, "site_url": site_url}, indent=2)
        entries = (data or {}).get("sitemap", [])
        if not isinstance(entries, list):
            entries = []
        result: dict[str, Any] = {
            "ok": True,
            "site_url": site_url,
            "sitemap_count": len(entries),
            "sitemaps": entries,
            "note": "Use this for submitted-sitemap status/errors; full Page Indexing report groups are not exposed as one bulk API report.",
        }
        return json.dumps(result, indent=2)

    @mcp.tool()
    def seo_check_crux(url: str, form_factor: str = "PHONE") -> str:
        """Check real-user Core Web Vitals through the Chrome UX Report API (requires AIZEE_CRUX_API_KEY)."""
        err = _validate_url(url)
        if err:
            return err
        factor = form_factor.upper()
        if factor not in {"PHONE", "DESKTOP", "TABLET"}:
            return json.dumps({"ok": False, "error": "form_factor must be PHONE, DESKTOP, or TABLET"}, indent=2)
        key = os.environ.get("AIZEE_CRUX_API_KEY")
        if not key:
            return json.dumps({
                "ok": False,
                "error": "CrUX API key is not configured",
                "instructions": "Create a Google Cloud API key enabled for Chrome UX Report API and set AIZEE_CRUX_API_KEY. The API is free within quota.",
            }, indent=2)
        endpoint = f"https://chromeuxreport.googleapis.com/v1/records:queryRecord?key={urllib.parse.quote(key, safe='')}"
        payload = {"url": url, "formFactor": factor, "metrics": ["largest_contentful_paint", "interaction_to_next_paint", "cumulative_layout_shift", "first_contentful_paint", "experimental_time_to_first_byte"]}
        data, api_error = _google_api_json("POST", endpoint, "", payload)
        if api_error:
            return json.dumps({"ok": False, "error": api_error, "url": url}, indent=2)
        metrics = ((data or {}).get("record") or {}).get("metrics") or {}
        extracted: dict[str, Any] = {}
        for name, item in metrics.items():
            if not isinstance(item, dict):
                continue
            percentiles = item.get("percentiles", {}) if isinstance(item.get("percentiles"), dict) else {}
            extracted[name] = {"p75": percentiles.get("p75"), "histogram": item.get("histogram", [])}
        return json.dumps({"ok": True, "url": url, "form_factor": factor, "metrics": extracted, "note": "CrUX is real-user field data over a rolling 28-day window; use PSI/Lighthouse for fresh lab regressions."}, indent=2)

    @mcp.tool()
    def seo_find_opportunities(gsc_data: str) -> str:
        """Find SEO opportunities from GSC data: striking distance, low CTR, content decay, cannibalization."""
        err = validate_query(gsc_data)
        if err:
            return err
        try:
            data = json.loads(gsc_data)
        except json.JSONDecodeError:
            return json.dumps({"ok": False, "error": "gsc_data must be valid JSON"})

        rows = data.get("rows", [])
        if not isinstance(rows, list):
            return json.dumps({"ok": False, "error": "GSC data must contain a 'rows' array"})

        # Expected CTR curve by position (Advanced Web Ranking 2024 organic CTR study)
        expected_ctr = {1: 0.28, 2: 0.15, 3: 0.11, 4: 0.07, 5: 0.05, 6: 0.04, 7: 0.03, 8: 0.025, 9: 0.02, 10: 0.015}

        striking_distance: list[dict[str, Any]] = []
        low_ctr: list[dict[str, Any]] = []
        cannibalization: dict[str, set[str]] = {}

        for row in rows:
            if not isinstance(row, dict):
                continue
            query = row.get("query", "")
            page = row.get("page", "")
            clicks = row.get("clicks", 0)
            impressions = row.get("impressions", 0)
            ctr = row.get("ctr", 0)
            try:
                position = float(row.get("position", 0))
            except (TypeError, ValueError):
                position = 0.0

            # Cannibalization: multiple pages for same query (deduplicate).
            # Bookkept FIRST so rows with invalid positions still count.
            if query and page:
                cannibalization.setdefault(query, set()).add(page)

            # Striking distance: pos 4-20, ≥20 impressions
            if 4 <= position <= 20 and impressions >= 20:
                striking_distance.append({"query": query, "page": page, "position": round(position, 1), "impressions": impressions, "clicks": clicks})

            # Low CTR: actual < expected for position (skip invalid/missing position)
            if position <= 0:
                continue
            pos_int = max(1, min(10, int(position)))
            expected = expected_ctr.get(pos_int, 0.01)
            if ctr < expected * 0.5 and impressions >= 10:
                low_ctr.append({"query": query, "page": page, "position": round(position, 1), "ctr": round(ctr * 100, 2), "expected_ctr": round(expected * 100, 2), "impressions": impressions})

        cannibalization_issues = [
            {"query": q, "pages": sorted(pages)}
            for q, pages in cannibalization.items()
            if len(pages) > 1
        ]

        result: dict[str, Any] = {
            "ok": True,
            "total_queries": len(rows),
            "striking_distance": sorted(striking_distance, key=lambda x: x["impressions"], reverse=True)[:20],
            "striking_distance_count": len(striking_distance),
            "low_ctr": sorted(low_ctr, key=lambda x: x["impressions"], reverse=True)[:20],
            "low_ctr_count": len(low_ctr),
            "cannibalization": cannibalization_issues[:20],
            "cannibalization_count": len(cannibalization_issues),
            "note": "Content decay requires time-series data (compare 28-day periods). Provide two GSC datasets for decay analysis.",
        }
        return json.dumps(result, indent=2)


def _classify_schema(item: Any) -> dict[str, Any]:
    """Classify a JSON-LD item as active/deprecated/unknown. Handles @graph containers."""
    schema_type = ""
    if isinstance(item, dict):
        # Handle @graph containers (multiple schemas in one script)
        if "@graph" in item:
            graph = item["@graph"]
            if isinstance(graph, list):
                if not graph:
                    return {"type": "@graph", "status": "EMPTY", "count": 0}
                return {"type": "@graph", "status": "CONTAINER", "count": len(graph)}
            elif isinstance(graph, dict):
                # @graph as single object - classify the inner item
                return _classify_schema(graph)
        schema_type = item.get("@type", "")
        if isinstance(schema_type, list):
            schema_type = schema_type[0] if schema_type else ""
    if schema_type in _ACTIVE_SCHEMA_TYPES:
        status = "ACTIVE"
    elif schema_type in _DEPRECATED_SCHEMA_TYPES:
        status = "DEPRECATED"
    else:
        status = "UNKNOWN"
    return {"type": schema_type, "status": status, "data": truncate(json.dumps(item, default=str), 300)}
