import discord
import time
import config
from datetime import datetime
from internal import *
# --------------------------------------------------------------- MAIN COMMANDS ---------------------------------------------------------------
async def wrap(interaction: discord.Interaction, year: int, guild_id: str, defer: bool):
    start_timer = time.perf_counter()
    actual_id = await check_id(defer, guild_id, interaction)
    DISCORD_SERVER = client.get_guild(actual_id)
    if DISCORD_SERVER is None: 
        return

    server_name = DISCORD_SERVER.name
    created =  DISCORD_SERVER.created_at
    wrap_name = f'{year} {server_name} Wrap' # Category with the following name
    start = datetime(year, 1, 1, tzinfo=TIME_ZONE)
    end = datetime.now(TIME_ZONE)

    if created.year <= start.year and start.year <= end.year:
        category =  discord.utils.get(interaction.guild.categories, name=wrap_name)
        if category is None:
            archive = await make_archive()
            config.DATA = await load_data(server_name, start.year)
            config.DATA.setdefault(server_name, {})[str(year)] = archive
            await create_wrap_category(interaction, wrap_name, start, archive)

            if start.year == end.year: # If start is the same as end, wrap in that year's timeframe.
                if start.date() < created.date():
                    start = created
            elif start.year < end.year: # If start is before end, wrap the year from start to new years.  
                end = datetime(start.year + 1, 1, 1, tzinfo=ZoneInfo("America/Los_Angeles"))

            await compile(interaction, start, end, archive, actual_id)
            await interaction.followup.send(f'{wrap_name} Wrapped!', ephemeral=True)
        else:
            await interaction.edit_original_response(content=f'Bro you already have {wrap_name} are you stupid?')
    else:
        await interaction.edit_original_response(content=f'{wrap_name} predates the dinosaurs!')

    elasped = time.perf_counter() - start_timer
    print(f'Wrapping Execution Time: {await time_taken(elasped)}')


async def unwrap(interaction: discord.Interaction, year: int, guild_id: str, defer: bool):
    start_timer = time.perf_counter()
    actual_id = await check_id(defer, guild_id, interaction)
    DISCORD_SERVER = client.get_guild(actual_id)
    if DISCORD_SERVER is None:
        return
    server_name = DISCORD_SERVER.name
    wrap_name = f'{year} {server_name} Wrap' # Category with the following name to be deleted.
    category =  discord.utils.get(interaction.guild.categories,name=wrap_name)

    if category is not None:
        for channels in interaction.guild.text_channels:
            if channels.category == category:
                await channels.delete()
        await category.delete()
        await interaction.edit_original_response(content=f'{wrap_name} was found and deleted!')
    else: 
        await interaction.edit_original_response(content=f'{wrap_name} was not found')

    elasped = time.perf_counter() - start_timer
    print(f'Unwrap Execution Time: {await time_taken(elasped)}')


async def extend_wrap(interaction: discord.Interaction, year: int, guild_id: str, defer: bool):
    start_timer = time.perf_counter()
    actual_id = await check_id(defer, guild_id, interaction)
    DISCORD_SERVER = client.get_guild(actual_id)
    if DISCORD_SERVER is None:
        return

    server_name = DISCORD_SERVER.name
    created =  DISCORD_SERVER.created_at
    wrap_name = f'{year} {server_name} Wrap' # Category with the following name
    start = datetime(year, 1, 1, tzinfo=TIME_ZONE)
    end = datetime.now(TIME_ZONE)

    if created.year <= start.year and start.year <= end.year:
        category =  discord.utils.get(interaction.guild.categories, name=wrap_name)
        if category:
            config.DATA = await load_data(server_name, start.year)
            archive = config.DATA.get(server_name, {}).get(str(year))
            if not archive:
                await interaction.edit_original_response(content=f'{wrap_name} didn\'t have life support!')
                return
            print(archive.keys())
            print(archive.get("last_updated"))
            start = archive["last_updated"]
            channels = archive["channel_ids"]
            print(f'Mapping Channels')
            for name in WRAP_CHANNELS:
                channels[name] = discord.utils.get(category.text_channels,name=f'{start.year}-{name}')
            await save_data()
            await clear_channel(channels["summary"])
            
            if start.year == end.year: # If start is the same as end, wrap in that year's timeframe.
                if start.date() < created.date():
                    start = created              
            elif start.year < end.year: # If start is before end, wrap the year from start to new years.  
                end = datetime(start.year + 1, 1, 1, tzinfo=ZoneInfo("America/Los_Angeles"))
            
            await compile(interaction, start, end, archive, actual_id)
            await interaction.followup.send(f'{wrap_name} Wrapped!', ephemeral=True)
        else:
            await interaction.edit_original_response(content=f'{wrap_name}: Can\'t extend this life!')
    else:
        await interaction.edit_original_response(content=f'{wrap_name} predates the dinosaurs!')

    elasped = time.perf_counter() - start_timer
    print(f'Extend_Wrap Execution Time: {await time_taken(elasped)}')


async def load_wrap(interaction: discord.Interaction, year: int, guild_id: str, defer: bool):
    start_timer = time.perf_counter()
    actual_id = await check_id(defer, guild_id, interaction)
    DISCORD_SERVER = client.get_guild(actual_id)
    if DISCORD_SERVER is None:
        return
    
    server_name = DISCORD_SERVER.name
    created =  DISCORD_SERVER.created_at
    wrap_name = f'{year} {server_name} Wrap' # Category with the following name
    start = datetime(year, 1, 1, tzinfo=TIME_ZONE)
    end = datetime.now(TIME_ZONE)

    if created.year <= start.year and start.year <= end.year:
        category =  discord.utils.get(interaction.guild.categories, name=wrap_name)
        if category is None:
            config.DATA = await load_data(server_name, start.year)
            archive = config.DATA.get(server_name, {}).get(str(year))

            if archive is None:
                await interaction.edit_original_response(content=f'{wrap_name} but it refused.')
                return

            category = await create_wrap_category(interaction, wrap_name, start, archive)
            
            if start.year == end.year: # If start is the same as end, wrap in that year's timeframe.
                if start.date() < created.date():
                    start = created              
            elif start.year < end.year: # If start is before end, wrap the year from start to new years.  
                end = datetime(start.year + 1, 1, 1, tzinfo=ZoneInfo("America/Los_Angeles"))
            
            await send_media(start, archive)
            await condenseSummary(start, archive, actual_id)            
            await interaction.followup.send(f'{wrap_name} Wrapped!', ephemeral=True)
        else:
            await interaction.edit_original_response(content=f'{wrap_name}: "If you wish to defeat me, train for another 3,000 years!"')
    else:
        await interaction.edit_original_response(content=f'{wrap_name} predates the dinosaurs!')

    elasped = time.perf_counter() - start_timer
    print(f'Load_Wrap Execution Time: {await time_taken(elasped)}')
# ------------------------------------------------------------------ Helpers ------------------------------------------------------------------
async def check_id(defer, guild_id, interaction):
    if defer:
        await interaction.response.defer(ephemeral=True)
    
    if guild_id is None:
        guild_id = DEV_ID
    else:
        try:
            guild_id = int(guild_id)
        except ValueError:
            await interaction.edit_original_response(content="Command is an Invalid Guild ID")
            return
        
        if client.get_guild(guild_id) is None:
            await interaction.edit_original_response(content='Invalid Guild ID')
            return
    
    return guild_id