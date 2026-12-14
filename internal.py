import asyncio
from bot import *
from data import *
from media import *
from summary import *
# ------------------------------------------------------------------- Compile -------------------------------------------------------------------
async def compile(interaction, start, end, archive: dict, guild_id: int):
    DISCORD_SERVER = client.get_guild(guild_id)
    print(f'Wrapping {DISCORD_SERVER.name} from {start.month}/{start.day}/{start.year} to {end.month}/{end.day}/{end.year} at {interaction.guild.name}! ({interaction.guild.id})')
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
    await save_data()
    await send_media(start, archive)
    await condenseSummary(start, archive, guild_id)
# -------------------------------------------------------------- SEARCH CHANNELS --------------------------------------------------------------
async def wrap_category(category, start, end, archive, interaction, discord_server):
    print(f'Wrapping... [{category}] category')   
    file_channels = category.text_channels + category.voice_channels
    for channel in category.text_channels:
        if not channel.permissions_for(interaction.guild.me).view_channel:
            # print(f"Skipping inaccessible channel: {channel.name}")
            return
        try:
            async for thread in channel.archived_threads(limit=None):
                file_channels.append(thread)
        except discord.Forbidden:
            print(f"Missing access to archived threads in #{channel.name}")
    
    await asyncio.gather(*(wrap_channel(channel, start, end, archive, discord_server) for channel in file_channels))


async def wrap_channel(channel, start, end, archive, discord_server):
    server_stats = archive["server_stats"]
    print(f'Searching... [{channel.name}]')
    async for message in channel.history(after=start, before=end, limit=None):
        if message.author.bot:
            continue

        user_id = message.author.id

        async with media_lock:
            archive["last_updated"] = max(
                archive["last_updated"] or message.created_at,
                message.created_at
            )
            server_stats["messages"] += 1

            if user_id in server_stats["active_members"]:
                server_stats["active_members"][user_id].total_messages += 1
            else:
                member = discord_server.get_member(user_id)
                if member:
                    server_stats["active_members"][user_id] = JARP_Member(member)

        await fetch_attachments(message, channel, archive)
        await fetch_embeds(message, channel, archive)
    print(f'Finished [{channel.name}]!')
        

async def create_wrap_category(interaction, wrap_name, start, archive):
    channels = archive["channel_ids"]

    category = await interaction.guild.create_category(wrap_name)
    for name in WRAP_CHANNELS:
        await interaction.guild.create_text_channel(f'{start.year}-{name}', category=category)
        channels[name] = discord.utils.get(category.text_channels,name=f'{start.year}-{name}')

    await interaction.followup.send(f'{start.year} Wrap Category and Channels Created!', ephemeral=True)

    return category


async def clear_channel(channel):
    print(f'Clearing {channel.name}')
    async for message in channel.history(limit=None):
        await message.delete()
# ---------------------------------------------------------------- SEND MEDIA! ----------------------------------------------------------------
async def send_media(start, archive: dict):
    channels = archive["channel_ids"]
    assets = archive["assets"]

    print(f'Sending Files...')
    for file in assets["files"]:
        if file.date > start:
            await channels["files"].send(embeds=file.attachments, view = MessageLinkView(file.message))
        else:
            continue

    print(f'Sending Art...')
    for art in assets["art"]:
        if art.date > start:
            await channels["art"].send(embeds=art.attachments, view = MessageLinkView(art.message))
        else:
            continue
    
    print(f'Sending Music...')
    for music in assets["music"]:
        if music.date > start:
            await channels["music"].send(embed=music.embed, view = MessageLinkView(music.message))
        else:
            continue

    print(f'Sending Media...')
    for media in assets["media"]:
        if media.date > start:
            await channels["media"].send(embed=media.embed, view = MessageLinkView(media.message))
        else:
            continue

    print(f'Sending Gifs...')
    for giphy in assets["gifs"].values():
        await channels["gifs"].send(embed=giphy.gif)
#- ---------------------------------------------------------------- SORTING ! -----------------------------------------------------------------
async def sort_data(archive: dict):
    assets = archive["assets"]
    server_stats = archive["server_stats"]
    print(f'Sorting Stuff!')

    for category in ("files", "media", "art"):
        assets[category] = sorted(assets[category], key=lambda item: item.date,)

    server_stats["active_members"] = dict(sorted(server_stats["active_members"].items(), key=lambda member: member[1].total_messages, reverse=True))
    server_stats["new_members"].sort(key=lambda item: item[0])
    assets["gifs"] = dict(sorted(assets["gifs"].items(), key=lambda item: (item[1].count, item[1].last_used)))