from bot import *
from misc.data import *

# -------------------------------------------------------------------- SUMMARY --------------------------------------------------------------------
async def condenseSummary(year: int, archive, guild_id):
    timer = time.perf_counter()
    DISCORD_SERVER = client.get_guild(guild_id)
    server_name = DISCORD_SERVER.name
    server_stats = archive["server_stats"]
    channels = archive["channel_ids"]

    summaries = [
        await summary_stats(year, DISCORD_SERVER, archive),
        await divider(f'Chronically Online {server_name} Members!'),
        await summary_active(archive),
        await divider("New Members!"),
        await summary_new(archive),
        await divider(f'{server_name}\'s Favorite GIF!'),
        server_stats["favorite_gif"]
    ]

    await clear_channel(channels["summary"])

    print(f'Sending Summaries!')
    for recap in summaries:
        for i in range(0, len(recap), 10):
            if recap:
                await channels["summary"].send(embeds=recap[i:i + 10])
    elapsed = time.perf_counter() - timer
    print(f'Summary: {await time_taken(elapsed)}')

async def summary_stats(start, discord_server, archive: dict):
    embeds = []
    icon = discord_server.icon.url
    server_name = discord_server.name
    wrap_name = f'{start.year} {server_name}'
    server_stats = archive["server_stats"]

    stats = discord.Embed(
        title=f'{wrap_name} Summary', 
        description="What's up my JARPERs?",
        color=discord.Color.blue()
    )
    stats.add_field(
        name="Server Stats",
        value=
        f'- {server_stats["messages"]} total messages!\n'
        f'- {server_stats["total_files"]} total files uploaded!\n'
        f'- {server_stats["total_art"]}~ total artworks created!\n'
        f'- {server_stats["total_media"]} total media shared!\n'
        f'- {server_stats["total_music"]} total music discovered!\n'
        f'- {server_stats["total_gifs"]} total gifs spammed!\n',
        inline=False
    )                                                                                    
    stats.add_field(
        name="New!",
        value=
        f'- {len(server_stats["new_members"])} new member(s)!',
        inline=False
    )
    stats.set_thumbnail(url=icon)
    embeds.append(stats)

    return embeds


async def summary_active(archive: dict):
    active_members = archive["server_stats"]["active_members"]
    embeds = []
    
    count = 1
    for _, member in list(active_members.items())[:5]:
        embed = await member.stats()
        embed.title = f'#{count} Chronically Online Members'
        count += 1
        embeds.append(embed)
    return embeds


async def summary_new(archive: dict):
    new_members = archive["server_stats"]["new_members"]
    embeds = []

    count = 1
    for _, member in new_members:
        embed = await member.stats()
        embed.title = f'NEW MEMBER #{count}!'
        count+=1
        embeds.append(embed)
    
    return embeds


async def divider(name: str):
    embed = discord.Embed(
        title=name,
        color=discord.Color.red()
    )
    return [embed]
