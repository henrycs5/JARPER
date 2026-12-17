import aiohttp
import asyncio
from urllib.parse import urlparse, urlunparse, urljoin
from bs4 import BeautifulSoup
from bot import *
from data import *
from media_embed import attachment_embed
# ------------------------------------------------------------------- Media --------------------------------------------------------------------
async def get_attachments(message, forward):
    attachments = []
    content = message
    if forward:
        content = forward
    for attached in content.attachments:
        if attached.filename.lower() == "image0.gif":
            continue

        embed = await attachment_embed(message)
        if forward:
            embed.set_footer(text="Forwarded Message")

        if attached.url:
            embed.set_image(url=attached.url)

        embed.title = attached.filename
        embed.url = attached.url
        attachments.append(embed)

    return attachments
# ------------------------------------------------------------------- Media --------------------------------------------------------------------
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
    timeout = aiohttp.ClientTimeout(total=10)

    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as response:
                response.raise_for_status()

                content_type = response.headers.get("Content-Type", "")

                if "text/html" not in content_type.lower():
                    return None

                html = await response.read()
                soup = BeautifulSoup(html, "html.parser")

                data = {}

                for tag in soup.find_all("meta"):
                    prop = tag.get("property")

                    if prop and prop.startswith("og:"):
                        data[prop[3:]] = tag.get("content")

                return data if data else None

    except aiohttp.ClientResponseError as e:
        return None

    except (aiohttp.ClientError, asyncio.TimeoutError) as e:
        return None

    return None


async def get_gif(url):
    if url is None:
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

    # Direct Klipy CDN
    if "klipy.com" in host:
        return None

    headers = {
        "User-Agent": "Mozilla/5.0"
    }

    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            timeout = aiohttp.ClientTimeout(total=10)
            async with session.get(url, timeout=timeout) as response:
                response.raise_for_status()

                content_type = response.headers.get(
                    "Content-Type", ""
                ).lower()

                if "text/html" not in content_type:
                    return None

                html = await response.text()
                soup = BeautifulSoup(html, "html.parser")

                # Giphy, Imgur, Klipy, and other webpage metadata
                for prop in ("og:image", "twitter:image"):
                    image = (
                        soup.find("meta", property=prop)
                        or soup.find("meta", attrs={"name": prop})
                    )

                    if image and image.get("content"):
                        image_url = urljoin(
                            str(response.url),
                            image["content"]
                        )

                        image_parsed = urlparse(image_url)

                        if (
                            image_parsed.scheme in ("http", "https")
                            and image_parsed.netloc
                        ):
                            return image_url

    except aiohttp.ClientResponseError as e:
        return None

    except (aiohttp.ClientError, TimeoutError, ValueError) as e:
        return None

    return None