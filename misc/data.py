import discord
import config
import json
import time
import os
import asyncio

from datetime import datetime
from misc.debug import *
from bot import *
from pathlib import Path

DATA_FOLDER = Path(__file__).resolve().parent.parent / "data"
DATA_FILE = DATA_FOLDER / "data.json"

LOADED_ARCHIVES = set()

FETCH_SEMAPHORE = asyncio.Semaphore(2)
DESERIALIZE_SEMAPHORE = asyncio.Semaphore(100)

PINNED_CATEGORIES = ("files", "art", "media", "music")


# ---------------------------------------------------------------- Archive State

def register_archive(server_name, year):
    LOADED_ARCHIVES.add((str(server_name), str(year)))


# ---------------------------------------------------------------- Data Helpers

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


def ensure_collection(value):
    return value if isinstance(value, (list, tuple, set)) else []


# ---------------------------------------------------------------- Channels

async def resolve_channel(channel_id):
    if isinstance(channel_id, (discord.abc.GuildChannel, discord.Thread)):
        return channel_id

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

    except (
        discord.NotFound,
        discord.Forbidden,
        discord.HTTPException
    ) as error:
        print(f"Failed to resolve channel {channel_id}: {error}")
        return None


async def deserialize_channels(channel_ids):
    resolved = {}

    for name, channel_id in channel_ids.items():
        channel = await resolve_channel(channel_id)

        if channel is None:
            print(f"Could not restore channel '{name}' ({channel_id})")

        resolved[name] = channel

    return resolved


# ---------------------------------------------------------------- Messages

def serialize_message(message):
    if message is None or isinstance(message, str):
        return message

    if isinstance(message, discord.Message):
        return message.jump_url

    if isinstance(message, dict):
        return (
            message.get("url")
            or message.get("message_url")
            or message.get("jump_url")
        )

    return None


def deserialize_message(data):
    if data is None or isinstance(data, str):
        return data

    if isinstance(data, dict):
        return (
            data.get("url")
            or data.get("message_url")
            or data.get("jump_url")
        )

    return None


# ---------------------------------------------------------------- Pinned Months

def validate_pinned_months(value):
    pinned_months = ensure_dict(value)
    validated = {}

    for category in PINNED_CATEGORIES:
        entries = ensure_collection(pinned_months.get(category))
        validated[category] = set()

        for item in entries:
            if not isinstance(item, (list, tuple)) or len(item) != 2:
                continue

            month, message_url = item

            if type(month) is not int or not 1 <= month <= 12:
                continue

            if not isinstance(message_url, str):
                continue

            validated[category].add((month, message_url))

    return validated


def serialize_pinned_months(pinned_months):
    return {
        category: [
            list(item)
            for item in sorted(
                ensure_collection(pinned_months.get(category)),
                key=lambda item: (item[0], item[1])
            )
            if isinstance(item, (list, tuple))
            and len(item) == 2
        ]
        for category in PINNED_CATEGORIES
    }


# ---------------------------------------------------------------- Archive Validation

def validate_archive(archive):
    if not isinstance(archive, dict):
        raise ValueError("Archive is not a valid dictionary.")

    if "last_updated" not in archive:
        archive["last_updated"] = archive.pop("lasted_updated", None)
    else:
        archive.pop("lasted_updated", None)

    archive["last_updated"] = parse_datetime(
        archive["last_updated"]
    ) if isinstance(archive["last_updated"], str) else archive["last_updated"]

    archive["channel_ids"] = ensure_dict(archive.get("channel_ids"))
    archive["server_stats"] = ensure_dict(archive.get("server_stats"))
    archive["assets"] = ensure_dict(archive.get("assets"))

    archive["pinned_months"] = validate_pinned_months(
        archive.get("pinned_months")
    )

    stats = archive["server_stats"]
    assets = archive["assets"]

    stats["active_members"] = ensure_dict(stats.get("active_members"))
    stats["new_members"] = ensure_list(stats.get("new_members"))
    stats["favorite_gif"] = ensure_list(stats.get("favorite_gif"))

    stats["total_music"] = stats.get("total_music", 0)

    if not isinstance(stats["total_music"], int):
        stats["total_music"] = 0

    for category in ("files", "media", "art", "music"):
        assets[category] = ensure_list(assets.get(category))

    assets["gifs"] = ensure_dict(assets.get("gifs"))

    return archive


# ---------------------------------------------------------------- Embeds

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


# ---------------------------------------------------------------- Members

def serialize_member(member):
    if isinstance(member, JARP_Member):
        data = member.to_dict()
        data["total_music"] = getattr(member, "total_music", 0)
        return data

    if isinstance(member, dict):
        member = dict(member)
        member.setdefault("total_music", 0)

    return member


# ---------------------------------------------------------------- Assets

def serialize_asset(asset):
    if isinstance(asset, Attachment):
        return {
            "type": "attachment",
            "date": to_json_datetime(asset.date),
            "attachments": serialize_embeds(asset.attachments),
            "message_url": serialize_message(asset.message)
        }

    if isinstance(asset, Media):
        return {
            "type": "media",
            "date": to_json_datetime(asset.date),
            "embed": serialize_embeds(asset.embed),
            "message_url": serialize_message(asset.message)
        }

    if isinstance(asset, dict):
        asset = dict(asset)

        if "message_url" not in asset and "message" in asset:
            asset["message_url"] = serialize_message(
                asset.pop("message")
            )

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
    asset.message = deserialize_message(
        data.get("message_url", data.get("message"))
    )

    if isinstance(asset, Attachment):
        asset.attachments = deserialize_embeds(data.get("attachments"))
    else:
        asset.embed = deserialize_embeds(data.get("embed"))

    return asset


# ---------------------------------------------------------------- GIFs

def serialize_gif(gif):
    if isinstance(gif, dict):
        gif = dict(gif)

        if "message_url" not in gif and "message" in gif:
            gif["message_url"] = serialize_message(
                gif.pop("message")
            )

        return gif

    return {
        "count": gif.count,
        "last_used": to_json_datetime(gif.last_used),
        "gif": serialize_embeds(gif.gif),
        "message_url": serialize_message(gif.message)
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
    gif.message = deserialize_message(
        data.get("message_url", data.get("message"))
    )

    return gif


# ---------------------------------------------------------------- Archive Serialization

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

        "pinned_months": serialize_pinned_months(
            archive["pinned_months"]
        ),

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


# ---------------------------------------------------------------- Asset Restoration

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
        asyncio.create_task(
            restore_asset(index, item, category)
        )
        for index, item in enumerate(items, 1)
    ]

    result = [None] * total

    for completed, task in enumerate(
        asyncio.as_completed(tasks), 1
    ):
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
        asset for asset in result
        if asset is not None
    ]

    print(
        f"Finished {category}: "
        f"{len(assets[category])} restored"
    )


async def deserialize_gifs(assets):
    items = list(assets["gifs"].items())
    total = len(items)

    print(f"Starting GIFs: {total} items")

    if not total:
        print("Finished GIFs: 0 restored")
        return

    tasks = [
        asyncio.create_task(
            restore_gif(index, gif_id, item)
        )
        for index, (gif_id, item) in enumerate(items, 1)
    ]

    gifs = {}

    for completed, task in enumerate(
        asyncio.as_completed(tasks), 1
    ):
        index, gif_id, gif, error = await task

        if error:
            print(
                f"Failed to restore GIF "
                f"{index}/{total}: {error}"
            )

        if gif is not None:
            gifs[gif_id] = gif

        if completed % 100 == 0 or completed == total:
            print(f"GIFs: {completed}/{total}")

    assets["gifs"] = gifs

    print(f"Finished GIFs: {len(gifs)} restored")


# ---------------------------------------------------------------- Archive Deserialization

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
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            print(f"Skipping invalid member ID: {user_id}")
            continue

        if isinstance(member, JARP_Member):
            members[user_id] = member
            continue

        if not isinstance(member, dict):
            print(f"Skipping invalid member: {user_id}")
            continue

        try:
            members[user_id] = JARP_Member.from_dict(member)

        except (KeyError, TypeError, ValueError) as error:
            print(
                f"Skipping incomplete member "
                f"{user_id}: {error}"
            )

    stats["active_members"] = members

    print("Restoring new members...")

    new_members = []

    for entry in stats["new_members"]:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            continue

        joined_at, member = entry

        if isinstance(member, dict):
            try:
                member = JARP_Member.from_dict(member)

            except (KeyError, TypeError, ValueError) as error:
                print(f"Skipping incomplete new member: {error}")
                continue

        elif not isinstance(member, JARP_Member):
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

    for category in PINNED_CATEGORIES:
        await deserialize_category(assets, category)

    await deserialize_gifs(assets)

    elapsed = time.perf_counter() - start_timer

    print(
        f"Archive Deserialization Time: "
        f"{await time_taken(elapsed)}"
    )

    return archive


# ---------------------------------------------------------------- JSON Conversion

def make_json_safe(value):
    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, discord.Message):
        return value.jump_url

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

    if isinstance(value, (list, tuple, set)):
        return [
            make_json_safe(item)
            for item in value
        ]

    return value


# ---------------------------------------------------------------- Save Data

async def save_data():
    start_timer = time.perf_counter()

    print("Saving Data!")

    converted = {
        server_name: {
            archive_name: (
                serialize_archive(archive)
                if (str(server_name), str(archive_name)) in LOADED_ARCHIVES
                else archive
            )
            for archive_name, archive in archives.items()
        }
        for server_name, archives in config.DATA.items()
    }

    converted = make_json_safe(converted)

    DATA_FOLDER.mkdir(parents=True, exist_ok=True)

    temp_path = DATA_FOLDER / "data.json.tmp"

    try:
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(converted, file, indent=4)

        os.replace(temp_path, DATA_FILE)

    except (OSError, TypeError, ValueError) as error:
        print(f"Failed to save data: {error}")

        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass

        raise

    elapsed = time.perf_counter() - start_timer

    print(
        f"Save Data Execution Time: "
        f"{await time_taken(elapsed)}"
    )


# ---------------------------------------------------------------- Load Data

async def load_data(server_name, year):
    start_timer = time.perf_counter()

    server_name = str(server_name)
    year = str(year)

    print("Loading Data...")

    try:
        print("Reading data.json...")

        with open(DATA_FILE, "r", encoding="utf-8-sig") as file:
            raw_data = file.read()

        if not raw_data.strip():
            print("data.json is empty. Starting with empty data.")
            data = {}
        else:
            data = json.loads(raw_data)

        print("Finished reading data.json.")

    except FileNotFoundError:
        print("No data.json found!")
        data = {}

    except json.JSONDecodeError as error:
        print(f"data.json contains invalid JSON: {error}")
        raise

    if data is None:
        print("data.json contains null. Starting with empty data.")
        data = {}

    if not isinstance(data, dict):
        raise ValueError(
            f"Invalid data.json format: expected a dictionary, "
            f"got {type(data).__name__}."
        )

    normalized_data = {}

    for loaded_server, archives in data.items():
        if not isinstance(archives, dict):
            print(f"Skipping invalid server data: {loaded_server}")
            continue

        normalized_data[str(loaded_server)] = {
            str(archive_year): archive
            for archive_year, archive in archives.items()
            if isinstance(archive, dict)
        }

    data = normalized_data

    # Preserve archives already loaded into memory.
    for loaded_server, loaded_year in tuple(LOADED_ARCHIVES):
        previous_archive = (
            config.DATA.get(loaded_server, {}).get(loaded_year)
        )

        if previous_archive is not None:
            data.setdefault(loaded_server, {})[loaded_year] = previous_archive

        else:
            LOADED_ARCHIVES.discard((loaded_server, loaded_year))

    data.setdefault(server_name, {})

    archive_key = (server_name, year)
    archive = data[server_name].get(year)

    if archive is not None and archive_key not in LOADED_ARCHIVES:
        print(f"Deserializing archive: {server_name}/{year}")

        try:
            data[server_name][year] = await deserialize_archive(archive)

        except (ValueError, TypeError, KeyError, AttributeError) as error:
            print(
                f"Failed to deserialize archive "
                f"{server_name}/{year}: {error}"
            )
            raise

        LOADED_ARCHIVES.add(archive_key)

        print(f"Finished deserializing archive: {server_name}/{year}")

    elif archive is None:
        print(f"No archive found for {server_name}/{year}")

    else:
        print(f"Archive already loaded: {server_name}/{year}")

    elapsed = time.perf_counter() - start_timer

    print(
        f"Load Data Execution Time: "
        f"{await time_taken(elapsed)}"
    )

    return data