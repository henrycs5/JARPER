import re
from bot import *
from misc.data import *
from media.embed import *
from media.stats import *
# ---------------------------------------------------------------- Attachments ----------------------------------------------------------------
async def fetch_attachments(message, channel, archive: dict):
    forward = None
    files = archive["assets"]["files"]
    server_stats = archive["server_stats"]
    user_id = message.author.id

    if message.attachments or message.message_snapshots:
        if message.message_snapshots:
            forward = message.message_snapshots[0]

        attachments = await get_attachments(message, forward)

        if attachments:
            attached = Attachment(attachments, message)
            is_special = await has_special(message, channel, attached, archive)

            async with media_lock:
                contains_member = user_id in server_stats["active_members"]

                server_stats["total_files"] += len(attachments)

                if contains_member:
                    server_stats["active_members"][user_id].total_files += len(attachments)

                if not is_special:
                    files.append(attached)


async def fetch_embeds(message, channel, archive: dict):
    stuff = message

    forward = None
    if message.message_snapshots:
        forward = message.message_snapshots[0]

    index = 0
    links = re.findall(r'https?://\S+', stuff.content)

    for url in links:
        url = normalize_url(url)

        if stuff.embeds and len(stuff.embeds) > index:
            if "gif" in url.lower():
                embed = stuff.embeds[index]
                await append_gif(message, embed, url, archive)
            else:
                media = Media(await get_embed(url, message, forward), message)
                await append_media(message, media, channel, archive)
        else:
            media = Media(await get_embed(url, message, forward), message)
            await append_media(message, media, channel, archive)

        index += 1