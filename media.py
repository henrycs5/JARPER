import discord
import aiohttp
import re
import aiohttp
import asyncio
from urllib.parse import urlparse, urlunparse, urljoin, parse_qs
from bs4 import BeautifulSoup
from bot import *
from data import *
# ---------------------------------------------------------------- Attachments ----------------------------------------------------------------
async def fetch_attachments(message, channel, archive: dict):
    user_id = message.author.id
    assets = archive["assets"]
    server_stats = archive["server_stats"]
    contains_member = user_id in server_stats["active_members"]

    forward = None
    if message.attachments or message.message_snapshots:
        if message.message_snapshots:
            forward = message.message_snapshots[0]

        attachments = await get_attachments(message, forward)
        if attachments:
            attached = Attachment(attachments, message)

            async with media_lock:
                server_stats["total_files"] += len(attachments)

                if contains_member:
                    server_stats["active_members"][user_id].total_files += len(attachments) or SPECIAL.get("music_creations")

                if channel.id == SPECIAL.get("art") or channel.id == SPECIAL.get("art_dummy"):
                    server_stats["total_art"] += len(attachments)

                    if contains_member:
                        server_stats["active_members"][user_id].total_art += len(attachments)

                    assets["art"].append(attached)
                else:
                    assets["files"].append(attached)


# get_attachments
async def get_attachments(message, forward):
    attachments = []
    content = message
    if forward:
        content = forward

    for attached in content.attachments:
        embed = await attachment_embed(message)

        if forward:
            embed.set_footer(text="Forwarded Message")

        if attached.url:
            embed.set_image(url=attached.url)

        embed.title = attached.filename
        embed.url = attached.url
        attachments.append(embed)

    return attachments


# attachment_embed
async def attachment_embed(message):
    embed = discord.Embed(
        title="Insert Title",
        color=discord.Color.blue()
    )
    embed.set_author(
        name=message.author.display_name,
        url=f"https://discord.com/users/{message.author.id}",
        icon_url=message.author.display_avatar.url
    )
    embed.add_field(
        name="Date",
        value=f"<t:{int(message.created_at.timestamp())}:F>",
        inline=False
    )
    return embed


# ------------------------------------------------------------------- Embeds --------------------------------------------------------------------
async def fetch_embeds(message, channel, archive: dict):
    user_id = message.author.id
    server_stats = archive["server_stats"]
    assets = archive["assets"]
    gifs_store = assets["gifs"]
    media_store = assets["media"]
    music_store = assets["music"]
    contains_member = user_id in server_stats["active_members"]
    stuff = message

    forward = None
    if message.attachments or message.message_snapshots:
        if message.message_snapshots:
            forward = message.message_snapshots[0]

    index = 0
    links = re.findall(r'https?://\S+', stuff.content)

    for url in links:
        url = normalize_url(url)

        if stuff.embeds and len(stuff.embeds) > index:
            embed = stuff.embeds[index]

            if "gif" in url.lower():
                async with media_lock:
                    server_stats["total_gifs"] += 1

                    if contains_member:
                        server_stats["active_members"][user_id].total_gifs += 1

                    if gifs_store.get(url):
                        gifs_store[url].update(message)
                    else:
                        gif = await frequent_gifs(embed, url, message)

                        if "klipy" in url:
                            gif.set_image(url=embed.thumbnail.url)

                        gifs_store[url] = Gif(gif, message)

                    server_stats["favorite_gif"] = [
                        max(
                            gifs_store.values(),
                            key=lambda gif: (gif.count, gif.last_used)
                        ).gif
                    ] if gifs_store else []

            else:
                media = Media(await get_embed(url, message, forward), message)

                async with media_lock:
                    server_stats["total_media"] += 1

                    if contains_member:
                        server_stats["active_members"][user_id].total_media += 1

                    if channel.id == SPECIAL.get("music_recommendations") or channel.id == SPECIAL.get("music_dummy"):
                        server_stats["total_music"] += 1

                        if contains_member:
                            server_stats["active_members"][user_id].total_music += 1

                        music_store.append(media)
                    else:
                        media_store.append(media)

        else:
            media = Media(await get_embed(url, message, forward), message)

            async with media_lock:
                server_stats["total_media"] += 1

                if contains_member:
                    server_stats["active_members"][user_id].total_media += 1

                if channel.id == SPECIAL.get("music_recommendations") or channel.id == SPECIAL.get("music_dummy"):
                    server_stats["total_music"] += 1

                    if contains_member:
                        server_stats["active_members"][user_id].total_music += 1

                    music_store.append(media)
                else:
                    media_store.append(media)

    index += 1


async def get_embed(url, message, forward):
    media = await media_embed(url, message)
    if not media.image:
        thumbnail = await add_media_image(url)
        media.set_image(url=thumbnail)
    if forward:
        media.set_footer(text="Forwarded Message")
    return media


async def add_media_image(url):
    if "youtube" in url or "youtu.be" in url:
        parsed = urlparse(url)
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [None])[0]
        elif parsed.path.startswith("/embed/") or parsed.path.startswith("/shorts/"):
            video_id = parsed.path.split("/")[2]
        elif parsed.netloc.endswith("youtu.be"):
            video_id = parsed.path.strip("/").split("/")[0]
        else:
            video_id = None

        if video_id:
            thumbnail = f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg"
            return thumbnail


async def frequent_gifs(gif_embed, link, message):
    data = await get_og_data(link)
    if data:
        title = data.get("title")
        image_url = data.get("url")
    else:
        title = link
        image_url = link
    image_url = await get_gif(image_url)

    embed = discord.Embed(
        title=title,
        color=discord.Color.blue(),
        url=gif_embed.url,
    )
    embed.add_field(
        name="GIF Count",
        value="1",
        inline=False
    )
    embed.add_field(
        name="Last Used",
        value=f'<t:{int(message.created_at.timestamp())}:R>',
        inline=False
    )
    embed.set_image(url=image_url)
    return embed

# ------------------------------------------------------------------- Media --------------------------------------------------------------------
async def media_embed(link, message):
    data = await get_og_data(link)
    the_title = data and data.get("title") or link
    if(len(the_title) > 256):
        the_title = link

    embed = discord.Embed(
        title=the_title,
        description= data and data.get("description"),
        color=discord.Color.blue(),
        url=link,
    )
    embed.set_author(
        name=message.author.display_name,
        url=f"https://discord.com/users/{message.author.id}",
        icon_url=message.author.display_avatar.url
    )

    if data and data.get("image"):
        embed.set_image(url=data.get("image"))

    if data and data.get("video"):
        embed.add_field(
            name="Video",
            value=f"[View Video]({data.get("video")})",
            inline=False
        )
    embed.add_field(
        name="Date Sent",
        value=f'<t:{int(message.created_at.timestamp())}:R>',
        inline=False
    )
    return embed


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
        # print(f"[Website] HTTP error {e.status}: {url}")
        return None

    except (aiohttp.ClientError, asyncio.TimeoutError) as e:
        # print(f"[Website] Request failed: {url} | {e}")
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
        # print(f"[GIF] HTTP {e.status}: {url}")
        return None

    except (aiohttp.ClientError, TimeoutError, ValueError) as e:
        # print(f"[GIF] Request failed: {url} | {e}")
        return None

    return None