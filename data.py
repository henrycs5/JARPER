import discord
import config
import json
import time
import os

from datetime import datetime
from time_stuff import *
from bot import *

LOADED_ARCHIVES = set()


def register_archive(server_name, year):
    LOADED_ARCHIVES.add((server_name, str(year)))


def to_json_datetime(value):
    return value.isoformat() if isinstance(value, datetime) else value


def serialize_message(message):
    if message is None:
        return None

    if isinstance(message, dict):
        return message

    return {
        "url": message.jump_url,
        "guild_id": message.guild.id if message.guild else None,
        "channel_id": message.channel.id,
        "message_id": message.id
    }


async def deserialize_message(data):
    if data is None:
        return None

    if not isinstance(data, dict):
        return data

    channel_id = data.get("channel_id")
    message_id = data.get("message_id")

    if not channel_id or not message_id:
        return None

    channel = client.get_channel(int(channel_id))

    if channel is None:
        try:
            channel = await client.fetch_channel(int(channel_id))
        except discord.HTTPException:
            return None

    try:
        return await channel.fetch_message(int(message_id))
    except discord.HTTPException:
        return None


def serialize_embeds(embeds):
    if isinstance(embeds, discord.Embed):
        return embeds.to_dict()

    if embeds is None:
        return None

    if not isinstance(embeds, (list, tuple)):
        return embeds

    return [
        embed.to_dict() if isinstance(embed, discord.Embed) else embed
        for embed in embeds
    ]


def deserialize_embeds(embeds):
    if isinstance(embeds, dict):
        return discord.Embed.from_dict(embeds)

    if embeds is None:
        return None

    if not isinstance(embeds, (list, tuple)):
        return embeds

    return [
        discord.Embed.from_dict(embed) if isinstance(embed, dict) else embed
        for embed in embeds
    ]


def serialize_member(member):
    if isinstance(member, JARP_Member):
        data = member.to_dict()
        data["total_music"] = getattr(member, "total_music", 0)
        return data

    if isinstance(member, dict):
        member.setdefault("total_music", 0)

    return member


def serialize_asset(asset):
    if isinstance(asset, Attachment):
        return {
            "type": "attachment",
            "date": to_json_datetime(asset.date),
            "attachments": serialize_embeds(asset.attachments),
            "message": serialize_message(asset.message)
        }

    if isinstance(asset, Media):
        return {
            "type": "media",
            "date": to_json_datetime(asset.date),
            "embed": serialize_embeds(asset.embed),
            "message": serialize_message(asset.message)
        }

    return asset


async def deserialize_asset(data, category):
    if isinstance(data, list):
        date, media, message_data = data
        message = await deserialize_message(message_data)

        asset = Attachment.__new__(Attachment) if category in ("files", "art") else Media.__new__(Media)

        asset.date = datetime.fromisoformat(date) if isinstance(date, str) else date
        asset.message = message

        if isinstance(asset, Attachment):
            asset.attachments = deserialize_embeds(media)
        else:
            asset.embed = deserialize_embeds(media)

        return asset

    date = data.get("date")

    if isinstance(date, str):
        date = datetime.fromisoformat(date)

    message = await deserialize_message(data.get("message"))

    if data["type"] == "attachment":
        asset = Attachment.__new__(Attachment)
        asset.attachments = deserialize_embeds(data.get("attachments"))
    else:
        asset = Media.__new__(Media)
        asset.embed = deserialize_embeds(data.get("embed"))

    asset.date = date
    asset.message = message

    return asset


def serialize_gif(gif):
    if isinstance(gif, dict):
        return gif

    return {
        "count": gif.count,
        "last_used": to_json_datetime(gif.last_used),
        "gif": serialize_embeds(gif.gif),
        "message": serialize_message(gif.message)
    }


async def deserialize_gif(data):
    if isinstance(data, Gif):
        return data

    message = await deserialize_message(data.get("message"))
    last_used = data.get("last_used")

    if isinstance(last_used, str):
        last_used = datetime.fromisoformat(last_used)

    gif = Gif.__new__(Gif)
    gif.count = data.get("count", 1)
    gif.last_used = last_used
    gif.gif = deserialize_embeds(data.get("gif"))
    gif.message = message

    return gif


def serialize_archive(archive):
    stats = archive["server_stats"]
    assets = archive["assets"]

    serialized_stats = {
        **stats,
        "active_members": {
            str(user_id): serialize_member(member)
            for user_id, member in stats["active_members"].items()
        },
        "new_members": [
            (
                to_json_datetime(joined_at),
                serialize_member(member)
            )
            for joined_at, member in stats["new_members"]
        ],
        "favorite_gif": [
            serialize_embeds(embed)
            for embed in stats["favorite_gif"]
        ],
        "total_music": stats.get("total_music", 0)
    }

    serialized_stats.pop("lasted_updated", None)

    return {
        **archive,
        "last_updated": to_json_datetime(
            archive.get("last_updated", archive.get("lasted_updated"))
        ),
        "channel_ids": {
            name: getattr(channel, "id", channel)
            for name, channel in archive["channel_ids"].items()
        },
        "server_stats": serialized_stats,
        "assets": {
            **assets,
            "files": [
                serialize_asset(asset)
                for asset in assets.get("files", [])
            ],
            "media": [
                serialize_asset(asset)
                for asset in assets.get("media", [])
            ],
            "art": [
                serialize_asset(asset)
                for asset in assets.get("art", [])
            ],
            "gifs": {
                gif_id: serialize_gif(gif)
                for gif_id, gif in assets.get("gifs", {}).items()
            },
            "music": [
                serialize_asset(music)
                for music in assets.get("music", [])
            ]
        }
    }


async def deserialize_archive(archive):
    stats = archive["server_stats"]
    assets = archive["assets"]

    if "last_updated" not in archive:
        archive["last_updated"] = archive.pop("lasted_updated", None)
    else:
        archive.pop("lasted_updated", None)

    if isinstance(archive.get("last_updated"), str):
        archive["last_updated"] = datetime.fromisoformat(archive["last_updated"])

    archive.setdefault("last_updated", None)

    channels = {}

    for name, channel_id in archive["channel_ids"].items():
        if channel_id is None:
            channel = None
        elif hasattr(channel_id, "id"):
            channel = channel_id
        else:
            try:
                channel = client.get_channel(int(channel_id))

                if channel is None:
                    channel = await client.fetch_channel(int(channel_id))

            except discord.HTTPException:
                print(f"Channel '{name}' ({channel_id}) is unavailable.")
                channel = None

        channels[name] = channel

    archive["channel_ids"] = channels

    stats["active_members"] = {
        str(user_id): member if isinstance(member, JARP_Member) else JARP_Member.from_dict(member)
        for user_id, member in stats["active_members"].items()
    }

    stats["new_members"] = [
        (
            datetime.fromisoformat(joined_at) if isinstance(joined_at, str) else joined_at,
            member if isinstance(member, JARP_Member) else JARP_Member.from_dict(member)
        )
        for joined_at, member in stats["new_members"]
    ]

    stats["favorite_gif"] = [
        deserialize_embeds(embed)
        for embed in stats.get("favorite_gif", [])
    ]

    stats["total_music"] = stats.get("total_music", 0)

    for category in ("files", "media", "art"):
        assets[category] = [
            await deserialize_asset(asset, category)
            for asset in assets.get(category, [])
        ]

    assets["gifs"] = {
        gif_id: await deserialize_gif(gif)
        for gif_id, gif in assets.get("gifs", {}).items()
    }

    assets["music"] = [
        await deserialize_asset(music, "music")
        for music in assets.get("music", [])
    ]

    return archive


def make_json_safe(value):
    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, (discord.abc.GuildChannel, discord.Thread)):
        return value.id

    if isinstance(value, discord.Embed):
        return make_json_safe(value.to_dict())

    if isinstance(value, JARP_Member):
        return make_json_safe(serialize_member(value))

    if isinstance(value, (Attachment, Media)):
        return make_json_safe(serialize_asset(value))

    if isinstance(value, Gif):
        return make_json_safe(serialize_gif(value))

    if isinstance(value, dict):
        return {
            str(key): make_json_safe(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [
            make_json_safe(item)
            for item in value
        ]

    return value


async def save_data():
    start_timer = time.perf_counter()
    print("Saving Data!")

    converted = {
        server_name: {
            archive_name: (
                serialize_archive(archive)
                if (server_name, str(archive_name)) in LOADED_ARCHIVES
                else archive
            )
            for archive_name, archive in archives.items()
        }
        for server_name, archives in config.DATA.items()
    }

    converted = make_json_safe(converted)

    temp_path = "data.json.tmp"

    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(converted, file, indent=4)

    os.replace(temp_path, "data.json")

    elapsed = time.perf_counter() - start_timer
    print(f"Save Data Execution Time: {await time_taken(elapsed)}")


async def load_data(server_name, year):
    start_timer = time.perf_counter()
    print("Loading Data...")

    try:
        with open("data.json", "r", encoding="utf-8") as file:
            data = json.load(file)

    except FileNotFoundError:
        print("No data.json found!")
        return {}

    for loaded_server, loaded_year in tuple(LOADED_ARCHIVES):
        previous_archive = config.DATA.get(loaded_server, {}).get(loaded_year)

        if previous_archive is not None:
            data.setdefault(loaded_server, {})[loaded_year] = previous_archive
        else:
            LOADED_ARCHIVES.discard((loaded_server, loaded_year))

    archive_key = (server_name, str(year))
    archive = data.get(server_name, {}).get(str(year))

    if archive is not None and archive_key not in LOADED_ARCHIVES:
        data[server_name][str(year)] = await deserialize_archive(archive)
        LOADED_ARCHIVES.add(archive_key)

    elapsed = time.perf_counter() - start_timer
    print(f"Load Data Execution Time: {await time_taken(elapsed)}")

    return data
