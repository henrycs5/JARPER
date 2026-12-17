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