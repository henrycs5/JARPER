import discord
import config
import json
import time
import os
import asyncio

from datetime import datetime
from debug import *
from bot import *

LOADED_ARCHIVES = set()

FETCH_SEMAPHORE = asyncio.Semaphore(2)
DESERIALIZE_SEMAPHORE = asyncio.Semaphore(100)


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


async def resolve_channel(channel_id):
    if isinstance(channel_id, (discord.abc.GuildChannel, discord.Thread)):
        return channel_id

    if not isinstance(channel_id, int):
        try:
            channel_id = int(channel_id)
        except (TypeError, ValueError):
            return None

    channel = client.get_channel(channel_id)

    if channel is not None:
        return channel

    try:
        async with FETCH_SEMAPHORE:
            return await client.fetch_channel(channel_id)

    except (discord.NotFound, discord.Forbidden, discord.HTTPException) as error:
        print(f"Failed to resolve channel {channel_id}: {error}")
        return None


async def deserialize_channels(channel_ids):
    resolved = {}

    for name, channel_id in channel_ids.items():
        channel = await resolve_channel(channel_id)

        if channel is not None:
            resolved[name] = channel
        else:
            print(f"Could not restore channel '{name}' ({channel_id})")
            resolved[name] = None

    return resolved


def serialize_message(message):
    if message is None:
        return None

    if isinstance(message, str):
        return message

    if isinstance(message, dict):
        return message.get("url")

    return {
        "url": message.jump_url,
        "guild_id": message.guild.id if message.guild else None,
        "channel_id": message.channel.id,
        "message_id": message.id
    }


def deserialize_message(data):
    if data is None:
        return None

    if isinstance(data, str):
        return data

    if isinstance(data, dict):
        return data.get("url")

    return None


def validate_archive(archive):
    if not isinstance(archive, dict):
        raise ValueError("Archive is not a valid dictionary.")

    archive.setdefault("last_updated", archive.pop("lasted_updated", None))

    if isinstance(archive["last_updated"], str):
        archive["last_updated"] = parse_datetime(archive["last_updated"])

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


def deserialize_asset(data, category):
    if isinstance(data, list):
        if len(data) != 3:
            return None

        date, media, message_data = data

        asset = (
            Attachment.__new__(Attachment)
            if category in ("files", "art")
            else Media.__new__(Media)
        )

        asset.date = parse_datetime(date)
        asset.message = deserialize_message(message_data)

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

    asset = (
        Attachment.__new__(Attachment)
        if asset_type == "attachment"
        else Media.__new__(Media)
    )

    asset.date = parse_datetime(data.get("date"))
    asset.message = deserialize_message(data.get("message"))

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


def deserialize_gif(data):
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
    gif.message = deserialize_message(data.get("message"))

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


async def restore_asset(index, item, category):
    async with DESERIALIZE_SEMAPHORE:
        try:
            asset = deserialize_asset(item, category)
            return index, asset, None

        except (
            discord.HTTPException,
            ValueError,
            TypeError,
            KeyError,
            AttributeError
        ) as error:
            return index, None, error


async def restore_gif(index, gif_id, item):
    async with DESERIALIZE_SEMAPHORE:
        try:
            gif = deserialize_gif(item)
            return index, gif_id, gif, None

        except (
            discord.HTTPException,
            ValueError,
            TypeError,
            KeyError,
            AttributeError
        ) as error:
            return index, gif_id, None, error


async def deserialize_category(assets, category):
    items = assets[category]
    total = len(items)

    print(f"Starting {category}: {total} items")

    if not total:
        print(f"Finished {category}: 0 restored")
        return

    tasks = [
        asyncio.create_task(restore_asset(index, item, category))
        for index, item in enumerate(items, 1)
    ]

    result = [None] * total

    for completed, task in enumerate(asyncio.as_completed(tasks), 1):
        index, asset, error = await task

        if error:
            print(
                f"Failed to restore {category} item "
                f"{index}/{total}: {error}"
            )

        if asset is not None:
            result[index - 1] = asset

        if completed % 100 == 0 or completed == total:
            print(f"{category}: {completed}/{total}")

    assets[category] = [
        asset for asset in result if asset is not None
    ]

    print(f"Finished {category}: {len(assets[category])} restored")


async def deserialize_gifs(assets):
    total = len(assets["gifs"])

    print(f"Starting GIFs: {total} items")

    if not total:
        print("Finished GIFs: 0 restored")
        return

    tasks = [
        asyncio.create_task(restore_gif(index, gif_id, item))
        for index, (gif_id, item) in enumerate(
            assets["gifs"].items(), 1
        )
    ]

    gifs = {}

    for completed, task in enumerate(asyncio.as_completed(tasks), 1):
        index, gif_id, gif, error = await task

        if error:
            print(f"Failed to restore GIF {index}/{total}: {error}")

        if gif is not None:
            gifs[gif_id] = gif

        if completed % 100 == 0 or completed == total:
            print(f"GIFs: {completed}/{total}")

    assets["gifs"] = gifs

    print(f"Finished GIFs: {len(gifs)} restored")


async def deserialize_archive(archive):
    start_timer = time.perf_counter()

    archive = validate_archive(archive)

    stats = archive["server_stats"]
    assets = archive["assets"]

    print("Restoring channels...")

    archive["channel_ids"] = await deserialize_channels(
        archive["channel_ids"]
    )

    print("Restoring active members...")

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

    print("Restoring new members...")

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

    print("Restoring favorite GIF...")

    stats["favorite_gif"] = [
        embed
        for item in stats["favorite_gif"]
        if (embed := deserialize_embeds(item)) is not None
    ]

    stats["total_music"] = stats.get("total_music", 0)

    for category in ("files", "art", "media", "music"):
        await deserialize_category(assets, category)

    await deserialize_gifs(assets)

    elapsed = time.perf_counter() - start_timer

    print(f"Archive Deserialization Time: {await time_taken(elapsed)}")

    return archive


def make_json_safe(value):
    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, discord.Message):
        return serialize_message(value)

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

    try:
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(converted, file, indent=4)

        os.replace(temp_path, "data.json")

    except (OSError, TypeError, ValueError) as error:
        print(f"Failed to save data: {error}")

        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass

        raise

    elapsed = time.perf_counter() - start_timer

    print(f"Save Data Execution Time: {await time_taken(elapsed)}")


async def load_data(server_name, year):
    start_timer = time.perf_counter()

    print("Loading Data...")

    try:
        print("Reading data.json...")

        with open("data.json", "r", encoding="utf-8") as file:
            data = json.load(file)

        print("Finished reading data.json.")

    except FileNotFoundError:
        print("No data.json found!")
        data = {}

    except json.JSONDecodeError as error:
        print(f"data.json contains invalid JSON: {error}")
        raise

    if not isinstance(data, dict):
        raise ValueError("data.json root is not a valid dictionary.")

    for loaded_server, loaded_year in tuple(LOADED_ARCHIVES):
        previous_archive = (
            config.DATA.get(loaded_server, {}).get(loaded_year)
        )

        if previous_archive is not None:
            data.setdefault(loaded_server, {})[loaded_year] = previous_archive

        else:
            LOADED_ARCHIVES.discard((loaded_server, loaded_year))

    if not isinstance(data.get(server_name), dict):
        data[server_name] = {}

    archive_key = (server_name, str(year))
    archive = data[server_name].get(str(year))

    if archive is not None and archive_key not in LOADED_ARCHIVES:
        print(f"Deserializing archive: {server_name}/{year}")

        data[server_name][str(year)] = await deserialize_archive(archive)

        LOADED_ARCHIVES.add(archive_key)

        print(f"Finished deserializing archive: {server_name}/{year}")

    elif archive is None:
        print(f"No archive found for {server_name}/{year}")

    else:
        print(f"Archive already loaded: {server_name}/{year}")

    elapsed = time.perf_counter() - start_timer

    print(f"Load Data Execution Time: {await time_taken(elapsed)}")

    return data