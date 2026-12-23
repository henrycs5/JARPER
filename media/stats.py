from bot import *
from misc.data import *
from media.extract import *
from media.embed import *
# ----------------------------------------------------------------- Stats ---------------------------------------------------------------------
async def append_gif(message, embed, url, archive: dict):
    server_stats = archive["server_stats"]
    gifs_store = archive["assets"]["gifs"]
    user_id = message.author.id

    async with media_lock:
        server_stats["total_media"] += 1
        server_stats["total_gifs"] += 1

        contains_member = user_id in server_stats["active_members"]
        if contains_member:
            server_stats["active_members"][user_id].total_gifs += 1

        existing_gif = gifs_store.get(url)

        if existing_gif:
            existing_gif.update(message)

    if not existing_gif:
        gif = await frequent_gifs(embed, url, message)

        if "klipy" in url:
            gif.set_image(url=embed.thumbnail.url)

        async with media_lock:
            existing_gif = gifs_store.get(url)

            if existing_gif:
                existing_gif.update(message)
            else:
                gifs_store[url] = Gif(gif, message)

    async with media_lock:
        server_stats["favorite_gif"] = [
            max(
                gifs_store.values(),
                key=lambda gif: (gif.count, gif.last_used)
            ).gif
        ] if gifs_store else []


async def append_media(message, media, channel, archive: dict):
    server_stats = archive["server_stats"]
    assets = archive["assets"]
    user_id = message.author.id

    is_special = False

    if not message.attachments:
        is_special = await has_special(message, channel, media, archive)

    async with media_lock:
        server_stats["total_media"] += 1

        contains_member = user_id in server_stats["active_members"]
        if contains_member:
            server_stats["active_members"][user_id].total_media += 1

        if not message.attachments and not is_special:
            assets["media"].append(media)

async def has_special(message, channel, media, archive):
    async with media_lock:
        return (
            await has_art(message, channel, media, archive)
            or await has_music(message, media, channel, archive)
        )


async def has_art(message, channel, media, archive):
    for key in SPECIAL:
        if "art" in key and channel.id == SPECIAL.get(key):
            server_stats = archive["server_stats"]
            art = archive["assets"]["art"]
            user_id = message.author.id

            server_stats["total_art"] += 1

            if user_id in server_stats["active_members"]:
                server_stats["active_members"][user_id].total_art += 1

            art.append(media)
            return True

    return False


async def has_music(message, media, channel, archive):
    for key in SPECIAL:
        if "music" in key and channel.id == SPECIAL.get(key):
            server_stats = archive["server_stats"]
            music = archive["assets"]["music"]
            user_id = message.author.id

            server_stats["total_music"] += 1

            if user_id in server_stats["active_members"]:
                server_stats["active_members"][user_id].total_music += 1

            music.append(media)
            return True

    return False