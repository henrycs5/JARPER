import discord
import os
from dotenv import load_dotenv
from bot import * 
from wraps import *
from misc.debug import *
from misc.download import *
from misc.youtube import *

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
# --------------------------------------------------------------- GLOBAL COMMANDS ---------------------------------------------------------------
@client.tree.command(name="april-fools", description="I'VE PLAYED THESE GAMES BEFORE!", guild=DEV_GUILD)
async def printer(interaction: discord.Interaction):
    embed = discord.Embed(title="april fools", url="https://youtu.be/dQw4w9WgXcQ", description="Happy April Fools!", color=discord.Color.red())
    embed.set_thumbnail(url="https://media.tenor.com/bkl4kbX9g8EAAAAe/speedddd.png")
    await interaction.response.send_message(embed=embed)
# ----------------------------------------------------------------- TEST SERVER ------------------------------------------------------------------
@client.tree.command(name="wrap", description="Creates a wrap category and recaps the entire discord server on a provided year.", guild=DEV_GUILD)
async def command_wrap(interaction: discord.Interaction, year: int, guild_id: str = None):
    await wrap(interaction, year, guild_id, True)


@client.tree.command(name="extend_wrap", description="Extends an already existing wrap category on a provided year", guild=DEV_GUILD)
async def command_extend_wrap(interaction: discord.Interaction, year: int, guild_id: str = None):
    await extend_wrap(interaction, year, guild_id, True)


@client.tree.command(name="unwrap", description="Deletes an entire wrap category and all associated channels on the provided year.", guild=DEV_GUILD)
async def command_unwrap(interaction: discord.Interaction, year: int, guild_id: str = None):
    await unwrap(interaction, year, guild_id, True)


@client.tree.command(name="rewrap", description="Rewraps a JARP year category.", guild=DEV_GUILD)
async def rewrap(interaction: discord.Interaction, year: int, guild_id: str = None):
    await interaction.response.defer(ephemeral=True)
    await unwrap(interaction, year, guild_id, False)
    await wrap(interaction, year, guild_id, False)


@client.tree.command(name="load_wrap", description="Loads a JARP year category from JSON data if present.", guild=DEV_GUILD)
async def command_load(interaction: discord.Interaction, year: int, guild_id: str = None):
    await load_wrap(interaction, year, guild_id, True)


@client.tree.command(name="rezero_wrap", description="Zeros a JARP year category and loads JSON data if present.", guild=DEV_GUILD)
async def rezero(interaction: discord.Interaction, year: int, guild_id: str = None):
    await interaction.response.defer(ephemeral=True)
    await unwrap(interaction, year, guild_id, False)
    await load_wrap(interaction, year, guild_id, False)

@client.tree.command(name="image", description="Downloads all files from an archived category being test server embed specific", guild=DEV_GUILD)
async def command_download_img(interaction: discord.Interaction):
    await download(interaction)

@client.tree.command(name="youtube", description="Downloads a YouTube from a URL", guild=DEV_GUILD)
async def command_download_yt(interaction: discord.Interaction, url: str, type: str):
    await handle_youtube_download(interaction, url, type)
# ---------------------------------------------------------------------------------------------------------------------------------------------
client.run(TOKEN) # "You really think I would upload my Discord token like that?"