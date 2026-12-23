import asyncio
from bot import *
from misc.data import *
from media.fetch import *
from summary import *
# ------------------------------------------------------------------- Compile -------------------------------------------------------------------
async def compile(interaction, start, end, archive: dict, guild_id: int):
    start_timer = time.perf_counter()
    DISCORD_SERVER = client.get_guild(guild_id)
    print(f'Wrapping [{DISCORD_SERVER.name}] from {start.month}/{start.day}/{start.year} to {end.month}/{end.day}/{end.year} at [{interaction.guild.name}]! ({interaction.guild.id})')
    server_stats = archive["server_stats"]
    
    print(f'Retrieving Members')
    for member in DISCORD_SERVER.members:
        if member.bot:
            continue
        if member.joined_at and member.joined_at.date() >= start.date():
            jarp_member = JARP_Member(member)
            server_stats["active_members"][member.id] = jarp_member
            server_stats["new_members"].append((member.joined_at, jarp_member))

    server_stats["new_members"].sort(key=lambda item: item[0], reverse=True)

    server_categories = []
    for key in CATEGORIES:
        category = DISCORD_SERVER.get_channel(CATEGORIES[key])
        if(category is not None):
            server_categories.append(category)
    await asyncio.gather(*(wrap_category(category, start, end, archive, interaction, DISCORD_SERVER) for category in server_categories))

    await sort_data(archive)
    elasped = time.perf_counter() - start_timer
    print(f'Fetching Media Execution Time: {await time_taken(elasped)}')
    
    await save_data()
    await asyncio.gather(
        condenseSummary(start, archive, guild_id),
        send_media(start, archive)
    )
# -------------------------------------------------------------- SEARCH CHANNELS --------------------------------------------------------------
async def wrap_category(category, start, end, archive, interaction, discord_server):
    start_timer = time.perf_counter()
    print(f'Wrapping... [{category}] category')   
    file_channels = []

    for channel in category.text_channels + category.voice_channels:
        permissions = channel.permissions_for(interaction.guild.me)
        if permissions.view_channel and permissions.read_message_history and channel.id:
            file_channels.append(channel)

    for channel in file_channels:
        if isinstance(channel, discord.TextChannel):
            try:
                async for thread in channel.archived_threads(limit=None):
                    file_channels.append(thread)
            except discord.Forbidden:
                print(f"Missing access to archived threads in #{channel.name}")
    
    await asyncio.gather(*(wrap_channel(channel, start, end, archive, discord_server) for channel in file_channels))
    elasped = time.perf_counter() - start_timer
    print(f'Finished Wrapping [{category}] category! ({await time_taken(elasped)})')   


async def wrap_channel(channel, start, end, archive, discord_server):
    midpoint = start + (end - start) / 2

    await asyncio.gather(
        wrap_month(channel, start, midpoint, archive, discord_server),
        wrap_month(channel, midpoint, end, archive, discord_server)
    )
    # print(f'Finished [{channel.name}] channel!')


async def wrap_month(channel, start, end, archive, discord_server):
    server_stats = archive["server_stats"]

    async for message in channel.history(after=start, before=end, limit=None):
        if message.author.bot:
            continue

        user_id = message.author.id

        async with media_lock:
            date = message.created_at.astimezone(TIME_ZONE)
            archive["last_updated"] = max(archive["last_updated"] or date, date)
            server_stats["messages"] += 1

            if user_id in server_stats["active_members"]:
                server_stats["active_members"][user_id].total_messages += 1
            else:
                member = discord_server.get_member(user_id)
                if member:
                    server_stats["active_members"][user_id] = JARP_Member(member)

        await fetch_attachments(message, channel, archive)
        await fetch_embeds(message, channel, archive)
        

async def create_wrap_category(interaction, wrap_name, start, archive):
    channels = archive["channel_ids"]

    category = await interaction.guild.create_category(wrap_name)
    for name in WRAP_CHANNELS:
        await interaction.guild.create_text_channel(f'{start.year}-{name}', category=category)
        channels[name] = discord.utils.get(category.text_channels,name=f'{start.year}-{name}')

    archive["pinned_months"] = {
        category: set()
        for category in PINNED_CATEGORIES
    }

    await interaction.followup.send(f'{start.year} Wrap Category and Channels Created!', ephemeral=True)

    return category
# ---------------------------------------------------------------- SEND MEDIA! ----------------------------------------------------------------
async def send_media(start, archive: dict):
    await asyncio.gather(
        send_files(start, archive),
        send_art(start, archive),
        send_music(start, archive),
        send_media_assets(start, archive),
        send_gifs(archive)
    )
    await save_data()


async def send_files(start, archive):
    channels = archive["channel_ids"]
    assets = archive["assets"]
    pinned = archive["pinned_months"]["files"]

    print('Sending Files...')
    timer = time.perf_counter()

    for file in assets["files"]:
        if file.date > start:
            message = await channels["files"].send(
                embeds=file.attachments,
                view=MessageLinkView(file.message)
            )

            month_key = (file.date.month, file.message)

            if not any(m == file.date.month for m, _ in pinned):
                await message.pin()
                pinned.add(month_key)

    elapsed = time.perf_counter() - timer
    print(f'Files: {await time_taken(elapsed)}')


async def send_art(start, archive):
    channels = archive["channel_ids"]
    assets = archive["assets"]
    pinned = archive["pinned_months"]["art"]

    print('Sending Art...')
    timer = time.perf_counter()

    for art in assets["art"]:
        if art.date > start:
            if isinstance(art, Attachment):
                message = await channels["art"].send(
                    embeds=art.attachments,
                    view=MessageLinkView(art.message)
                )
            else:
                message = await channels["art"].send(
                    embed=art.embed,
                    view=MessageLinkView(art.message)
                )

            month_key = (art.date.month, art.message)

            if not any(m == art.date.month for m, _ in pinned):
                await message.pin()
                pinned.add(month_key)

    elapsed = time.perf_counter() - timer
    print(f'Art: {await time_taken(elapsed)}')


async def send_music(start, archive):
    channels = archive["channel_ids"]
    assets = archive["assets"]
    pinned = archive["pinned_months"]["music"]

    print('Sending Music...')
    timer = time.perf_counter()

    for music in assets["music"]:
        if music.date > start:
            if isinstance(music, Media):
                message = await channels["music"].send(
                    embed=music.embed,
                    view=MessageLinkView(music.message)
                )
            else:
                message = await channels["music"].send(
                    embeds=music.attachments,
                    view=MessageLinkView(music.message)
                )

            month_key = (music.date.month, music.message)

            if not any(m == music.date.month for m, _ in pinned):
                await message.pin()
                pinned.add(month_key)

    elapsed = time.perf_counter() - timer
    print(f'Music: {await time_taken(elapsed)}')


async def send_media_assets(start, archive):
    channels = archive["channel_ids"]
    assets = archive["assets"]
    pinned = archive["pinned_months"]["media"]

    print('Sending Media...')
    timer = time.perf_counter()

    for media in assets["media"]:
        if media.date > start:
            message = await channels["media"].send(
                embed=media.embed,
                view=MessageLinkView(media.message)
            )

            month_key = (media.date.month, media.message)

            if not any(m == media.date.month for m, _ in pinned):
                await message.pin()
                pinned.add(month_key)

    elapsed = time.perf_counter() - timer
    print(f'Media: {await time_taken(elapsed)}')


async def send_gifs(archive):
    channels = archive["channel_ids"]
    assets = archive["assets"]

    print('Sending Gifs...')
    timer = time.perf_counter()

    gifs = list(assets["gifs"].values())

    for i in range(0, len(gifs), 10):
        batch = gifs[i:i + 10]

        await channels["gifs"].send(
            embeds=[giphy.gif for giphy in batch]
        )

    elapsed = time.perf_counter() - timer
    print(f'Gifs: {await time_taken(elapsed)}')
#- ---------------------------------------------------------------- SORTING ! -----------------------------------------------------------------
async def sort_data(archive: dict):
    assets = archive["assets"]
    server_stats = archive["server_stats"]
    # print(f'Sorting Stuff!')

    for category in ("files", "media", "music", "art"):
        assets[category] = sorted(assets[category], key=lambda item: item.date)

    server_stats["active_members"] = dict(sorted(server_stats["active_members"].items(), key=lambda member: member[1].total_messages, reverse=True))
    server_stats["new_members"].sort(key=lambda item: item[0])
    assets["gifs"] = dict(sorted(assets["gifs"].items(), key=lambda item: (item[1].count, item[1].last_used)))