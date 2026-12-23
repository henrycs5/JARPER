import aiohttp
import asyncio
from urllib.parse import urlparse, urlunparse, urljoin
from bs4 import BeautifulSoup
from bot import *
from misc.data import *
# ------------------------------------------------------------------- Media --------------------------------------------------------------------
def get_meta(soup, *properties):
    for prop in properties:
        tag = (
            soup.find("meta", property=prop)
            or soup.find("meta", attrs={"name": prop})
        )

        if tag and tag.get("content"):
            return tag["content"]

    return None


def normalize_url(url):
    parsed = urlparse(url)

    if parsed.hostname and parsed.hostname.endswith("oginstagram.com"):
        parsed = parsed._replace(
            netloc="www.instagram.com",
            query="",
            fragment=""
        )

    return urlunparse(parsed)


async def get_og_data(url):
    try:
        async with client.session.get(
            url,
            timeout=aiohttp.ClientTimeout(total=10)
        ) as response:
            response.raise_for_status()

            if "text/html" not in response.headers.get(
                "Content-Type", ""
            ).lower():
                return None

            soup = BeautifulSoup(
                await response.read(),
                "html.parser"
            )

            data = {
                tag["property"][3:]: tag["content"]
                for tag in soup.find_all("meta", property=True)
                if tag["property"].startswith("og:")
                and tag.get("content")
            }

            return data or None

    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        return None


async def get_gif(url):
    if not url:
        return None

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()

    # Discord media
    if host in ("cdn.discordapp.com", "media.discordapp.net"):
        return url

    # Tenor
    if host.endswith("tenor.com"):
        return urlunparse(parsed._replace(
            netloc="c.tenor.com",
            path=parsed.path.removeprefix("/m/")
        ))

    # Klipy
    if "klipy.com" in host:
        return None

    try:
        async with client.session.get(
            url,
            timeout=aiohttp.ClientTimeout(total=10)
        ) as response:
            response.raise_for_status()

            if "text/html" not in response.headers.get(
                "Content-Type", ""
            ).lower():
                return None

            soup = BeautifulSoup(
                await response.read(),
                "html.parser"
            )

            image = get_meta(
                soup,
                "og:image",
                "twitter:image"
            )

            if not image:
                return None

            image_url = urljoin(str(response.url), image)
            image_parsed = urlparse(image_url)

            if (
                image_parsed.scheme in ("http", "https")
                and image_parsed.netloc
            ):
                return image_url

    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        return None