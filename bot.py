import discord
import aiohttp
from discord.ext import commands
from config import *

class Client(commands.Bot):
    async def on_ready(self):
        print(f'Logged on as {self.user}!')
        for guild in client.guilds:
            try:
                synced = await self.tree.sync(guild=guild)
                print(f'Synced {len(synced)} commands to {guild.name} ({guild.id})')
            except Exception as e:
                print(f'Error syncing commands: {e}')
            
    async def on_message(self, message):
        if message.author == self.user: 
            return
        
        if message.content.startswith(jarp_ids["YNC"]):
            await message.channel.send(jarp_ids["BEPT"])

    async def setup_hook(self):
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=10),
            headers={"User-Agent": "Mozilla/5.0"}
    )
    async def close(self):
        await self.session.close()
        await super().close()

class MessageLinkView(discord.ui.View):
    def __init__(self, message_url):
        super().__init__()
        self.add_item(
            discord.ui.Button(
                label="Jump to Original Message",
                url=message_url,
                style=discord.ButtonStyle.link
            )
        )


intents = discord.Intents.default()
intents.message_content = True
intents.members = True
client = Client(command_prefix="!", intents=intents)
DEV_GUILD = discord.Object(id=SPECIAL["JARP Archival"])
DEV_ID = SPECIAL["JARP Archival"]