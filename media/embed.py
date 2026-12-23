import discord
from urllib.parse import urlparse, parse_qs
from bot import *
from misc.data import *
from media.extract import *
# ------------------------------------------------------------------ Embeds -------------------------------------------------------------------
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

async def attachment_embed(message):
    date = message.created_at.astimezone(TIME_ZONE)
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
        value=f'<t:{int(date.timestamp())}:F>',
        inline=False
    )
    return embed


async def get_embed(url, message, forward):
    media = await media_embed(url, message)
    if not media.image:
        thumbnail = await add_media_image(url)
        if thumbnail:
            media.set_image(url=thumbnail)
    if forward:
        media.set_footer(text="Forwarded Message")
    return media


async def frequent_gifs(gif_embed, link, message):
    data = await get_og_data(link)
    date = message.created_at.astimezone(TIME_ZONE)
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
        value=f'<t:{int(date.timestamp())}:F>',
        inline=False
    )
    embed.set_image(url=image_url)
    return embed
# ----------------------------------------------------------------- HELPERS -------------------------------------------------------------------
async def media_embed(link, message):
    data = await get_og_data(link)
    date = message.created_at.astimezone(TIME_ZONE)
    the_title = data and data.get("title") or link
    if len(the_title) > 256:
        the_title = link

    embed = discord.Embed(
        title=the_title,
        description=data and data.get("description"),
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

    embed.add_field(
        name="Date Sent",
        value=f'<t:{int(date.timestamp())}:F>',
        inline=False
    )
    return embed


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