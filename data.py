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


def parse_datetime(value):
    if isinstance(value, datetime):
        return value

    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None

    return None


def ensure_dict(value):
    return value if isinstance(value, dict) else {}


def ensure_list(value):
    return value if isinstance(value, list) else []


def validate_archive(archive):
    if not isinstance(archive, dict):
        raise ValueError("Archive is not a valid dictionary.")

    archive.setdefault("last_updated", archive.pop("lasted_updated", None))
    archive["last_updated"] = parse_datetime(archive["last_updated"]) if isinstance(archive["last_updated"], str) else archive["last_updated"]

    archive["channel_ids"] = ensure_dict(archive.get("channel_ids"))
    archive["server_stats"] = ensure_dict(archive.get("server_stats"))
    archive["assets"] = ensure_dict(archive.get("assets"))

    stats = archive["server_stats"]
    assets = archive["assets"]

    stats["active_members"] = ensure_dict(stats.get("active_members"))
    stats["new_members"] = ensure_list(stats.get("new_members"))
    stats["favorite_gif"] = ensure_list(stats.get("favorite_gif"))
    stats.setdefault("total_music", 0)

    if not isinstance(stats["total_music"], int):
        stats["total_music"] = 0

    assets["files"] = ensure_list(assets.get("files"))
    assets["media"] = ensure_list(assets.get("media"))
    assets["art"] = ensure_list(assets.get("art"))
    assets["music"] = ensure_list(assets.get("music"))
    assets["gifs"] = ensure_dict(assets.get("gifs"))

    return archive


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

    try:
        channel = client.get_channel(int(channel_id))

        if channel is None:
            channel = await client.fetch_channel(int(channel_id))

        return await channel.fetch_message(int(message_id))

    except (discord.HTTPException, ValueError, TypeError):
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
        try:
            return discord.Embed.from_dict(embeds)
        except (TypeError, ValueError):
            return None

    if embeds is None:
        return None

    if not isinstance(embeds, (list, tuple)):
        return embeds

    result = []

    for embed in embeds:
        if isinstance(embed, dict):
            try:
                result.append(discord.Embed.from_dict(embed))
            except (TypeError, ValueError):
                continue
        else:
            result.append(embed)

    return result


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
        if len(data) != 3:
            return None

        date, media, message_data = data

        asset = Attachment.__new__(Attachment) if category in ("files", "art") else Media.__new__(Media)

        asset.date = parse_datetime(date)
        asset.message = await deserialize_message(message_data)

        if isinstance(asset, Attachment):
            asset.attachments = deserialize_embeds(media)
        else:
            asset.embed = deserialize_embeds(media)

        return asset

    if not isinstance(data, dict):
        return None

    asset_type = data.get(
        "type",
        "attachment" if category in ("files", "art") else "media"
    )

    if asset_type not in ("attachment", "media"):
        return None

    asset = Attachment.__new__(Attachment) if asset_type == "attachment" else Media.__new__(Media)

    asset.date = parse_datetime(data.get("date"))
    asset.message = await deserialize_message(data.get("message"))

    if isinstance(asset, Attachment):
        asset.attachments = deserialize_embeds(data.get("attachments"))
    else:
        asset.embed = deserialize_embeds(data.get("embed"))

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

    if not isinstance(data, dict):
        return None

    gif = Gif.__new__(Gif)
    gif.count = data.get("count", 1)

    if not isinstance(gif.count, int):
        gif.count = 1

    gif.last_used = parse_datetime(data.get("last_used"))
    gif.gif = deserialize_embeds(data.get("gif"))
    gif.message = await deserialize_message(data.get("message"))

    return gif


def serialize_archive(archive):
    archive = validate_archive(archive)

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
            if isinstance(member, (JARP_Member, dict))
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
        "last_updated": to_json_datetime(archive.get("last_updated")),
        "channel_ids": {
            name: getattr(channel, "id", channel)
            for name, channel in archive["channel_ids"].items()
        },
        "server_stats": serialized_stats,
        "assets": {
            **assets,
            "files": [
                serialize_asset(asset)
                for asset in assets["files"]
            ],
            "media": [
                serialize_asset(asset)
                for asset in assets["media"]
            ],
            "art": [
                serialize_asset(asset)
                for asset in assets["art"]
            ],
            "gifs": {
                gif_id: serialize_gif(gif)
                for gif_id, gif in assets["gifs"].items()
            },
            "music": [
                serialize_asset(music)
                for music in assets["music"]
            ]
        }
    }


async def deserialize_archive(archive):
    archive = validate_archive(archive)

    stats = archive["server_stats"]
    assets = archive["assets"]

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

            except (discord.HTTPException, ValueError, TypeError):
                print(f"Channel '{name}' ({channel_id}) is unavailable.")
                channel = None

        channels[name] = channel

    archive["channel_ids"] = channels

    members = {}

    for user_id, member in stats["active_members"].items():
        if isinstance(member, JARP_Member):
            members[str(user_id)] = member
            continue

        if not isinstance(member, dict):
            print(f"Skipping invalid member: {user_id}")
            continue

        try:
            members[str(user_id)] = JARP_Member.from_dict(member)
        except (KeyError, TypeError, ValueError) as error:
            print(f"Skipping incomplete member {user_id}: {error}")

    stats["active_members"] = members

    new_members = []

    for entry in stats["new_members"]:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            continue

        joined_at, member = entry

        if not isinstance(member, (JARP_Member, dict)):
            continue

        if isinstance(member, dict):
            try:
                member = JARP_Member.from_dict(member)
            except (KeyError, TypeError, ValueError) as error:
                print(f"Skipping incomplete new member: {error}")
                continue

        new_members.append((parse_datetime(joined_at), member))

    stats["new_members"] = new_members

    stats["favorite_gif"] = [
        embed
        for item in stats["favorite_gif"]
        if (embed := deserialize_embeds(item)) is not None
    ]

    stats["total_music"] = stats.get("total_music", 0)

    for category in ("files", "media", "art", "music"):
        assets[category] = [
            asset
            for item in assets[category]
            if (asset := await deserialize_asset(item, category)) is not None
        ]

    gifs = {}

    for gif_id, item in assets["gifs"].items():
        gif = await deserialize_gif(item)

        if gif is not None:
            gifs[gif_id] = gif

    assets["gifs"] = gifs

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
        data = {}

    except json.JSONDecodeError:
        print("data.json is empty or contains invalid JSON!")
        data = {}

    if not isinstance(data, dict):
        print("data.json root is not a valid dictionary!")
        data = {}

    for loaded_server, loaded_year in tuple(LOADED_ARCHIVES):
        previous_archive = config.DATA.get(loaded_server, {}).get(loaded_year)

        if previous_archive is not None:
            data.setdefault(loaded_server, {})[loaded_year] = previous_archive
        else:
            LOADED_ARCHIVES.discard((loaded_server, loaded_year))

    if not isinstance(data.get(server_name), dict):
        data[server_name] = {}

    archive_key = (server_name, str(year))
    archive = data[server_name].get(str(year))

    if archive is not None and archive_key not in LOADED_ARCHIVES:
        try:
            data[server_name][str(year)] = await deserialize_archive(archive)
            LOADED_ARCHIVES.add(archive_key)

        except (ValueError, TypeError, KeyError) as error:
            print(f"Could not load archive {server_name}/{year}: {error}")

    elapsed = time.perf_counter() - start_timer
    print(f"Load Data Execution Time: {await time_taken(elapsed)}")

    return data
