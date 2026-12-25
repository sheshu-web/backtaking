from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_VISIBLE_TEXT_CHARS = 12000
MAX_REDIRECTS = 5
REQUEST_TIMEOUT_SECONDS = 15.0

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Deconstruct/1.0"
)


class ScrapeError(Exception):
    """Raised when a target URL cannot be safely fetched or parsed."""


@dataclass
class ScrapedPage:
    url: str
    title: str = ""
    meta_description: str = ""
    headings: list[str] = field(default_factory=list)
    visible_text: str = ""
    tech_clues: list[str] = field(default_factory=list)
    status_code: int = 200


def normalize_url(raw_url: str) -> str:
    candidate = raw_url.strip()
    if not candidate:
        raise ScrapeError("Please provide a non-empty URL.")

    if not re.match(r"^https?://", candidate, re.IGNORECASE):
        if "://" in candidate:
            raise ScrapeError("Only http:// and https:// URLs are supported.")
        candidate = f"https://{candidate}"

    parsed = urlparse(candidate)
    if parsed.scheme not in ("http", "https"):
        raise ScrapeError("Only http:// and https:// URLs are supported.")
    if not parsed.hostname:
        raise ScrapeError("Invalid URL: missing hostname.")
    if parsed.username or parsed.password:
        raise ScrapeError("URLs with embedded credentials are not supported.")

    return candidate


def _assert_public_host(hostname: str) -> None:
    lower = hostname.lower().rstrip(".")
    if lower in ("localhost", "localhost.localdomain") or lower.endswith(".local"):
        raise ScrapeError("Private or local network URLs cannot be fetched.")

    try:
        addr_info = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ScrapeError(f"Could not resolve hostname '{hostname}'. Check the URL and try again.") from exc

    if not addr_info:
        raise ScrapeError(f"Could not resolve hostname '{hostname}'.")

    for entry in addr_info:
        ip_str = entry[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise ScrapeError("Private, loopback, or reserved IP addresses cannot be fetched.")


def _detect_tech_clues(html_lower: str, soup: BeautifulSoup, headers: httpx.Headers) -> list[str]:
    clues: list[str] = []

    def add(label: str) -> None:
        if label not in clues:
            clues.append(label)

    # Response headers
    powered_by = headers.get("x-powered-by", "").strip()
    if powered_by:
        add(f"Header X-Powered-By: {powered_by}")
    server = headers.get("server", "").strip()
    if server:
        for token, label in [
            ("cloudflare", "Cloudflare"),
            ("vercel", "Vercel"),
            ("netlify", "Netlify"),
            ("nginx", "Nginx"),
            ("gunicorn", "Gunicorn"),
            ("uvicorn", "Uvicorn"),
            ("caddy", "Caddy"),
        ]:
            if token in server.lower():
                add(label)

    if headers.get("x-vercel-id"):
        add("Vercel Hosting")
    if headers.get("x-nf-request-id"):
        add("Netlify Hosting")
    if headers.get("cf-ray"):
        add("Cloudflare CDN")

    # Meta generator tag
    generator = soup.find("meta", attrs={"name": re.compile(r"^generator$", re.I)})
    if generator and generator.get("content"):
        add(f"Generator: {str(generator['content']).strip()[:60]}")

    # Script / stylesheet URLs and HTML markers
    asset_urls = " ".join(
        str(tag.get("src") or tag.get("href") or "")
        for tag in soup.find_all(["script", "link"])
    ).lower()
    combined = f"{html_lower[:250000]}\n{asset_urls}"

    markers: list[tuple[str, str]] = [
        ("__next_data__", "Next.js"),
        ("/_next/", "Next.js"),
        ("__nuxt__", "Nuxt"),
        ("/_nuxt/", "Nuxt"),
        ("sveltekit", "SvelteKit"),
        ("__sveltekit", "SvelteKit"),
        ("data-reactroot", "React"),
        ("react-dom", "React"),
        ("ng-version", "Angular"),
        ("astro-island", "Astro"),
        ("gatsby", "Gatsby"),
        ("wp-content/", "WordPress"),
        ("cdn.shopify.com", "Shopify"),
        ("webflow", "Webflow"),
        ("framerusercontent", "Framer"),
        ("tailwindcss", "Tailwind CSS"),
        ("js.stripe.com", "Stripe"),
        ("supabase", "Supabase"),
        ("firebase", "Firebase"),
        ("auth0", "Auth0"),
        ("clerk.", "Clerk"),
        ("sentry", "Sentry"),
        ("posthog", "PostHog"),
        ("googletagmanager", "Google Tag Manager"),
        ("intercom", "Intercom"),
        ("algolia", "Algolia"),
        ("graphql", "GraphQL"),
        ("monaco-editor", "Monaco Editor"),
        ("codemirror", "CodeMirror"),
        ("excalidraw", "Excalidraw"),
        ("tiptap", "Tiptap"),
        ("prosemirror", "ProseMirror"),
    ]

    for needle, label in markers:
        if needle in combined:
            add(label)

    # Check for canvas / SVG heavy interactive apps
    if soup.find("canvas"):
        add("HTML5 Canvas")
    if soup.find("input", attrs={"type": "search"}):
        add("Search Input")
    if soup.find("form"):
        add("HTML Form")

    return clues[:16]


def _extract_meta(soup: BeautifulSoup, *attrs_list: dict) -> str:
    for attrs in attrs_list:
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            text = re.sub(r"\s+", " ", str(tag["content"])).strip()
            if text:
                return text
    return ""


async def fetch_and_extract(raw_url: str) -> ScrapedPage:
    url = normalize_url(raw_url)
    current_url = url
    headers: Optional[httpx.Headers] = None
    body_bytes = b""
    status_code = 200

    async with httpx.AsyncClient(
        timeout=REQUEST_TIMEOUT_SECONDS,
        follow_redirects=False,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            parsed = urlparse(current_url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise ScrapeError("Invalid redirect target.")
            _assert_public_host(parsed.hostname)

            try:
                async with client.stream("GET", current_url) as response:
                    status_code = response.status_code
                    if status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location")
                        if not location:
                            raise ScrapeError("Redirect response missing Location header.")
                        current_url = urljoin(current_url, location)
                        continue

                    if status_code in (401, 403, 429):
                        raise ScrapeError(
                            f"Target site returned HTTP {status_code} and blocked automated fetching. "
                            "Switch to 'Describe App' and paste a short summary instead."
                        )
                    if status_code >= 400:
                        raise ScrapeError(f"Target site returned HTTP {status_code}.")

                    content_type = response.headers.get("content-type", "").lower()
                    if content_type and not any(
                        t in content_type for t in ("text/html", "application/xhtml", "text/plain")
                    ):
                        raise ScrapeError(
                            f"Expected an HTML page, but received '{content_type.split(';')[0]}'."
                        )

                    chunks: list[bytes] = []
                    total = 0
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > MAX_RESPONSE_BYTES:
                            break
                        chunks.append(chunk)
                    body_bytes = b"".join(chunks)
                    headers = response.headers
                    break
            except httpx.TimeoutException as exc:
                raise ScrapeError(
                    "Timed out while fetching the URL (15s limit). Try describing the app manually."
                ) from exc
            except httpx.RequestError as exc:
                raise ScrapeError(f"Network error while fetching URL: {exc}") from exc
        else:
            raise ScrapeError("Too many redirects while fetching the URL.")

    if headers is None:
        raise ScrapeError("No response received from the target URL.")

    html = body_bytes.decode("utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    tech_clues = _detect_tech_clues(html.lower(), soup, headers)

    # Extract title and meta description before mutating soup
    title = ""
    if soup.title and soup.title.string:
        title = re.sub(r"\s+", " ", soup.title.string).strip()
    if not title:
        title = _extract_meta(
            soup,
            {"property": "og:title"},
            {"name": "twitter:title"},
        )

    meta_description = _extract_meta(
        soup,
        {"name": re.compile(r"^description$", re.I)},
        {"property": "og:description"},
        {"name": "twitter:description"},
    )

    # Collect headings for structural product clues
    headings: list[str] = []
    seen_headings: set[str] = set()
    for tag in soup.find_all(["h1", "h2", "h3"]):
        text = re.sub(r"\s+", " ", tag.get_text(" ", strip=True))
        if 2 <= len(text) <= 140 and text.lower() not in seen_headings:
            seen_headings.add(text.lower())
            headings.append(text)
            if len(headings) >= 24:
                break

    # Strip non-visible boilerplate tags
    for tag in soup(["script", "style", "noscript", "svg", "iframe", "template"]):
        tag.decompose()

    # Prefer main/article content if substantial, otherwise fall back to body
    root = soup.find("main") or soup.find("article") or soup.body or soup
    raw_text = root.get_text(separator="\n", strip=True)
    lines = []
    seen_lines: set[str] = set()
    for line in raw_text.splitlines():
        cleaned = re.sub(r"\s+", " ", line).strip()
        if len(cleaned) < 2:
            continue
        key = cleaned.lower()
        if key in seen_lines:
            continue
        seen_lines.add(key)
        lines.append(cleaned)

    visible_text = "\n".join(lines)[:MAX_VISIBLE_TEXT_CHARS]

    if not title and not meta_description and len(visible_text) < 40:
        raise ScrapeError(
            "This page appears to be heavily client-rendered or empty with no readable HTML text. "
            "Switch to 'Describe App' and briefly describe what it does."
        )

    return ScrapedPage(
        url=current_url,
        title=title,
        meta_description=meta_description,
        headings=headings,
        visible_text=visible_text,
        tech_clues=tech_clues,
        status_code=status_code,
    )
