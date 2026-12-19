import discord
import os
import json
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from dotenv import load_dotenv
# --------------------------------------------------------------------- ASSETS ---------------------------------------------------------------------
load_dotenv()
IDS = os.getenv("JARP_ID")
file_path = Path(__file__).resolve().parent / "data" / IDS
with open(file_path) as file:
    jarp_ids = json.load(file)

TIME_ZONE = ZoneInfo("America/Los_Angeles")
CATEGORIES = jarp_ids["CATEGORIES"]
SPECIAL = jarp_ids["SPECIAL"]
WRAP_CHANNELS = ["summary", "files", "art", "music", "media", "gifs"]
sum_descript = jarp_ids["sum_descript"]
media_lock = asyncio.Lock()

DATA = {}

async def make_archive():
    archive = {
        "last_updated": None,
        "pinned_months": {
            "files": set(),
            "art": set(),
            "media": set(),
            "music": set()
        },
        "channel_ids": {},
        "server_stats": {
            "messages": 0,
            "total_files": 0,
            "total_art": 0,
            "total_media": 0,
            "total_music": 0,
            "total_gifs": 0,
            "favorite_gif": None,
            "active_members": {},
            "new_members": []
        },
        "assets": {
            "files": [],
            "art": [],
            "media": [], 
            "music": [],
            "gifs": {} 
        }
    }
    return archive
# ------------------------------------------------------------------ JARP_Member ------------------------------------------------------------------
class JARP_Member():
    def __init__(self, member):
        self.display_name = member.display_name
        self.user = member.name
        self.id = member.id
        self.avatar = member.display_avatar.url
        self.joined = member.joined_at.astimezone(TIME_ZONE)
        self.total_messages = 0
        self.total_files = 0
        self.total_art = 0
        self.total_media = 0
        self.total_music = 0
        self.total_gifs = 0

    async def stats(self):
        embed = discord.Embed(
            description=
                f'- Sent {self.total_messages} messages this year!\n'
                f'- Uploaded {self.total_files} files this year!\n'
                f'- Created {self.total_art} artworks this year!\n'
                f'- Shared {self.total_media} links this year!\n'
                f'- Discovered {self.total_music} songs this year!\n'
                f'- Spammed {self.total_gifs} gifs this year!\n'
                f'- Joined <t:{int(self.joined.timestamp())}:R>',
            color=discord.Color.blue()
        )
        embed.set_author(
            name=f'@{self.display_name}',
            url=f"https://discord.com/users/{self.id}",
        )
        embed.set_thumbnail(url=self.avatar)
        return embed
    
    @classmethod
    def from_dict(cls, data):
        member = cls.__new__(cls)

        member.display_name = data["display_name"]
        member.user = data["user"]
        member.id = data["id"]
        member.avatar = data["avatar"]
        member.joined = datetime.fromisoformat(data["joined"])
        member.total_messages = data["total_messages"]
        member.total_files = data["total_files"]
        member.total_art = data["total_art"]
        member.total_media = data["total_media"]
        member.total_music = data["total_music"]
        member.total_gifs = data["total_gifs"]

        return member

    def to_dict(self):
        return {
            "display_name": self.display_name,
            "user": self.user,
            "id": self.id,
            "avatar": self.avatar,
            "joined": self.joined.isoformat(),
            "total_messages": self.total_messages,
            "total_files": self.total_files,
            "total_art": self.total_art,
            "total_media": self.total_media,
            "total_gifs": self.total_gifs
        }
# ------------------------------------------------------------------ Classses -------------------------------------------------------------------
class Attachment():
    def __init__(self, attachments, message):
        self.date = message.created_at.astimezone(TIME_ZONE)
        self.attachments = attachments
        self.message = message.jump_url

class Media():
    def __init__(self, embed, message):
        self.date = message.created_at.astimezone(TIME_ZONE)
        self.embed = embed
        self.message = message.jump_url

class Gif():
    def __init__(self, gif, message):
        self.count = 1
        self.last_used = message.created_at.astimezone(TIME_ZONE)
        self.gif = gif 
        self.message = message.jump_url

    def update(self, message):
        self.count += 1
        self.last_used = message.created_at.astimezone(TIME_ZONE)
        self.gif.set_field_at(0, name="GIF Count", value=self.count, inline=False)
        self.gif.set_field_at(1, name="Last Used", value=f'<t:{int(self.last_used.timestamp())}:R>', inline=False)
    
