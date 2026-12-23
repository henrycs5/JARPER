from bot import *

async def time_taken(elapsed):
    parts = []
    minutes, seconds = divmod(int(elapsed), 60)
    hours, minutes = divmod(minutes, 60)
    milliseconds = int((elapsed % 1) * 1000)

    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if seconds or not parts:
        parts.append(f"{seconds}s")

    parts.append(f"{milliseconds}ms")

    return " ".join(parts)

async def clear_channel(channel):
    print(f'Clearing {channel.name}')
    async for message in channel.history(limit=None):
        await message.delete()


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