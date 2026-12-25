import asyncio
import re
import yt_dlp
import time
import discord
import subprocess

from pathlib import Path
from misc.debug import *


# ==========================================
# CONFIGURATION
# ==========================================

DOWNLOAD_FOLDER = Path(__file__).resolve().parent.parent / "data" / "youtube"
DOWNLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

FFMPEG_LOCATION = r"C:\ffmpeg\bin"
FFMPEG_EXE = Path(FFMPEG_LOCATION) / "ffmpeg.exe"

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
DOWNLOAD_COOLDOWN = 30

COMPRESSION_LEVELS = [26, 30, 34, 38]

USER_COOLDOWNS = {}


# ==========================================
# FILE HANDLING
# ==========================================

def safe_filename(name):
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    name = name.strip(" .")
    return name or "youtube_download"


def unique_path(path):
    if not path.exists():
        return path

    counter = 1

    while True:
        new_path = path.with_name(
            f"{path.stem} ({counter}){path.suffix}"
        )

        if not new_path.exists():
            return new_path

        counter += 1


def cleanup_file(path):
    """Safely remove a temporary downloaded file."""

    if not path:
        return

    path = Path(path)

    try:
        path.unlink(missing_ok=True)
        print(f"Cleaned up: {path.name}")

    except OSError as error:
        print(f"Could not remove {path.name}: {error}")


# ==========================================
# COOLDOWN
# ==========================================

def check_cooldown(user_id):
    current_time = time.monotonic()
    last_used = USER_COOLDOWNS.get(user_id, 0)

    remaining = DOWNLOAD_COOLDOWN - (
        current_time - last_used
    )

    if remaining > 0:
        return False, remaining

    USER_COOLDOWNS[user_id] = current_time

    return True, 0


# ==========================================
# YOUTUBE INFORMATION
# ==========================================

def get_youtube_info(url):
    options = {
        "quiet": False,
        "no_warnings": False,
        "noplaylist": True,
        "skip_download": True,
        "js_runtimes": {
            "node": {}
        },
        "remote_components": ["ejs:github"],
    }

    with yt_dlp.YoutubeDL(options) as ydl:
        return ydl.extract_info(url, download=False)


# ==========================================
# VIDEO COMPRESSION
# ==========================================

def compress_video(input_path):
    input_path = Path(input_path)

    if not FFMPEG_EXE.exists():
        raise FileNotFoundError(
            f"FFmpeg was not found at: {FFMPEG_EXE}"
        )

    compressed_path = unique_path(
        input_path.with_name(
            f"{input_path.stem}_compressed.mp4"
        )
    )

    original_size = input_path.stat().st_size

    print(f"\nCompressing: {input_path.name}")
    print(f"Original size: {original_size / (1024 * 1024):.2f} MB")

    try:
        for crf in COMPRESSION_LEVELS:

            print(f"\nTrying compression level: CRF {crf}")

            command = [
                str(FFMPEG_EXE),
                "-i", str(input_path),
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-crf", str(crf),
                "-vf", "scale=w='min(1280,iw)':h=-2",
                "-c:a", "aac",
                "-b:a", "96k",
                "-movflags", "+faststart",
                "-y",
                str(compressed_path)
            ]

            process = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace"
            )

            if process.returncode != 0:
                raise RuntimeError(
                    f"FFmpeg compression failed:\n"
                    f"{process.stderr[-2000:]}"
                )

            if not compressed_path.exists():
                raise FileNotFoundError(
                    "FFmpeg did not produce a compressed video."
                )

            compressed_size = compressed_path.stat().st_size

            print(
                f"Compressed size: "
                f"{compressed_size / (1024 * 1024):.2f} MB"
            )

            if compressed_size <= MAX_FILE_SIZE:
                print("Compression successful.")
                break

            print("Still too large. Trying stronger compression...")

        compressed_size = compressed_path.stat().st_size

        if compressed_size >= original_size:
            print("Compression did not reduce file size.")

            cleanup_file(compressed_path)

            return {
                "path": str(input_path),
                "file_size": original_size,
                "compressed": False,
                "under_limit": original_size <= MAX_FILE_SIZE,
            }

        cleanup_file(input_path)

        return {
            "path": str(compressed_path),
            "file_size": compressed_size,
            "compressed": True,
            "under_limit": compressed_size <= MAX_FILE_SIZE,
        }

    except Exception:
        cleanup_file(compressed_path)
        raise


# ==========================================
# YOUTUBE DOWNLOADER
# ==========================================

def download_youtube_sync(url, file_type):
    file_type = file_type.lower()

    if file_type not in ("mp3", "mp4"):
        raise ValueError("Choose mp3 or mp4.")

    info = get_youtube_info(url)

    original_title = info.get(
        "title",
        "youtube_download"
    )

    filename = safe_filename(original_title)

    save_path = unique_path(
        DOWNLOAD_FOLDER / f"{filename}.{file_type}"
    )

    options = {
        "outtmpl": str(save_path.with_suffix("")) + ".%(ext)s",
        "noplaylist": True,
        "quiet": False,
        "no_warnings": False,
        "ffmpeg_location": FFMPEG_LOCATION,
        "js_runtimes": {
            "node": {}
        },
        "remote_components": ["ejs:github"],
    }

    if file_type == "mp4":
        options.update({
            "format": "bv*+ba/b",
            "merge_output_format": "mp4",
        })

    else:
        options.update({
            "format": "bestaudio/best",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "0",
            }],
        })

    with yt_dlp.YoutubeDL(options) as ydl:
        ydl.download([url])

    expected_path = save_path.with_suffix(f".{file_type}")

    if not expected_path.exists():
        raise FileNotFoundError(
            f"Download finished, but no .{file_type} file "
            f"was found for '{original_title}'. "
            "Check the yt-dlp and FFmpeg output."
        )

    file_size = expected_path.stat().st_size

    result = {
        "path": str(expected_path),
        "title": original_title,
        "filename": expected_path.name,
        "file_size": file_size,
        "under_limit": file_size <= MAX_FILE_SIZE,
        "compressed": False,
    }

    if file_type == "mp4" and not result["under_limit"]:

        print("\nVideo exceeds the attachment limit.")
        print("Starting automatic compression...")

        compression_result = compress_video(expected_path)

        result.update(compression_result)

        result["filename"] = Path(
            result["path"]
        ).name

    return result


async def download_youtube(url, file_type):
    return await asyncio.to_thread(
        download_youtube_sync,
        url,
        file_type
    )


# ==========================================
# DISCORD DOWNLOAD HANDLER
# ==========================================

async def handle_youtube_download(
    interaction: discord.Interaction,
    url: str,
    file_type: str
):

    start_time = time.perf_counter()

    allowed, remaining = check_cooldown(
        interaction.user.id
    )

    if not allowed:
        await interaction.response.send_message(
            f"Please wait **{remaining:.1f} seconds** "
            "before downloading again.",
            ephemeral=True
        )
        return

    await interaction.response.defer()

    result = None
    upload_successful = False

    try:
        result = await download_youtube(
            url,
            file_type
        )

        size_mb = result["file_size"] / (1024 * 1024)

        if result["under_limit"]:

            compression_message = ""

            if result["compressed"]:
                compression_message = (
                    "\n✅ Video automatically compressed."
                )

            initial_content = (
                f"**Download complete!**\n"
                f"Your {file_type.upper()} is ready:\n"
                f"**{result['title']}**\n"
                f"**File size:** {size_mb:.2f} MB\n"
                f"**Original Video:** <{url}>\n"
                f"{compression_message}"
            )

            # Send the attachment and wait for Discord to finish uploading.
            sent_message = await interaction.followup.send(
                content=initial_content,
                file=discord.File(result["path"]),
                wait=True
            )

            upload_successful = True

            # Calculate time after the upload finishes.
            elapsed = time.perf_counter() - start_time

            # Edit the same message to include the execution time.
            await sent_message.edit(
                content=(
                    f"{initial_content}"
                    f"**Time taken:** {await time_taken(elapsed)}"
                )
            )

        else:

            elapsed = time.perf_counter() - start_time

            await interaction.followup.send(
                content=(
                    f"**Download complete, but the file is still "
                    f"too large to attach.**\n"
                    f"**Title:** {result['title']}\n"
                    f"**Final size:** {size_mb:.2f} MB\n"
                    f"**Limit:** "
                    f"{MAX_FILE_SIZE / (1024 * 1024):.2f} MB\n"
                    f"**Time taken:** {await time_taken(elapsed)}\n"
                    f"**Original Video:** <{url}>\n"
                    "The downloaded file is still saved on JARPER."
                )
            )

    except Exception as error:
        await interaction.followup.send(
            f"**Download failed:** {error}",
            ephemeral=True
        )

    finally:
        if result and result["under_limit"] and upload_successful:
            cleanup_file(result["path"])


# ==========================================
# SLASH COMMAND
# ==========================================

# @bot.tree.command(
#     name="youtube",
#     description="Download YouTube audio or video"
# )
# async def youtube(
#     interaction: discord.Interaction,
#     url: str,
#     file_type: str
# ):
#     await handle_youtube_download(
#         interaction,
#         url,
#         file_type
#     )