import re
import json
import hashlib
import asyncio
import tempfile
import tkinter as tk
import time
import shutil
import av

from tkinter import simpledialog, messagebox
from PIL import Image, ImageTk
from pathlib import Path
from urllib.parse import urlparse, unquote
from datetime import datetime
from bot import *
from misc.debug import *


DOWNLOAD_FOLDER = Path(__file__).resolve().parent.parent / "data" / "download"
DOWNLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

HASH_FILE = DOWNLOAD_FOLDER / "download_hashes.json"

PREVIEW_CONCURRENCY = 4
PREVIEW_WIDTH = 480

TEMP_PREFIX = "jarper_preview_"
TEMP_MAX_AGE = 86400

IMAGE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif",
    ".webp", ".bmp", ".tiff", ".avif"
}

VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".webm", ".mkv",
    ".avi", ".m4v", ".mpeg", ".mpg"
}

AUDIO_EXTENSIONS = {
    ".mp3", ".wav", ".ogg", ".m4a",
    ".flac", ".aac", ".opus", ".wma"
}

CONTENT_EXTENSIONS = {
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/quicktime": ".mov",
    "audio/mpeg": ".mp3",
    "audio/ogg": ".ogg",
    "audio/mp4": ".m4a",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp"
}


def get_content_extension(content_type):
    content_type = (
        content_type or ""
    ).split(";")[0].strip().lower()

    return CONTENT_EXTENSIONS.get(content_type)


def cleanup_temp_folders():
    now = time.time()

    for folder in DOWNLOAD_FOLDER.glob(f"{TEMP_PREFIX}*"):
        try:
            if not folder.is_dir():
                continue

            age = now - folder.stat().st_mtime

            if age > TEMP_MAX_AGE:
                shutil.rmtree(folder, ignore_errors=True)

        except OSError:
            pass


def load_image_hashes():
    if not HASH_FILE.exists():
        return {
            "saved": [],
            "skipped": [],
            "files": {}
        }

    try:
        with HASH_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)

        return {
            "saved": data.get("saved", []),
            "skipped": data.get("skipped", []),
            "files": data.get("files", {})
        }

    except (json.JSONDecodeError, OSError):
        return {
            "saved": [],
            "skipped": [],
            "files": {}
        }


def save_image_hashes(hashes):
    with HASH_FILE.open("w", encoding="utf-8") as file:
        json.dump(hashes, file, indent=4)


def get_image_hash(image_path):
    sha256 = hashlib.sha256()

    with open(image_path, "rb") as file:
        for chunk in iter(lambda: file.read(8192), b""):
            sha256.update(chunk)

    return sha256.hexdigest()


def make_unique_path(path):
    if not path.exists():
        return path

    counter = 1

    while True:
        new_path = path.with_name(
            f"{path.stem}_{counter}{path.suffix}"
        )

        if not new_path.exists():
            return new_path

        counter += 1


def get_filename(url, index, fallback_extension=".jpg"):
    filename = unquote(Path(urlparse(url).path).name)

    if not filename:
        filename = f"file_{index}{fallback_extension}"

    filename = re.sub(r'[<>:"/\\|?*]', "_", filename)

    if not Path(filename).suffix:
        filename += fallback_extension

    return filename


def get_media_type(url, content_type=None):
    extension = Path(
        urlparse(url).path
    ).suffix.lower()

    if extension in IMAGE_EXTENSIONS:
        return "image"

    if extension in VIDEO_EXTENSIONS:
        return "video"

    if extension in AUDIO_EXTENSIONS:
        return "audio"

    content_type = (
        content_type or ""
    ).lower().split(";")[0].strip()

    if content_type.startswith("image/"):
        return "image"

    if content_type.startswith("video/"):
        return "video"

    if content_type.startswith("audio/"):
        return "audio"

    return "unknown"


def get_embed_date(embed, message):
    text = []

    if embed.title:
        text.append(embed.title)

    if embed.description:
        text.append(embed.description)

    for field in embed.fields:
        text.append(field.name or "")
        text.append(field.value or "")

    if embed.footer and embed.footer.text:
        text.append(embed.footer.text)

    text = "\n".join(text)

    match = re.search(
        r"Date:\s*<t:(\d+)(?::[tTdDfFR])?>",
        text,
        re.IGNORECASE
    )

    if not match:
        match = re.search(
            r"<t:(\d+)(?::[tTdDfFR])?>",
            text
        )

    if match:
        date = datetime.fromtimestamp(
            int(match.group(1))
        ).astimezone()
    else:
        date = message.created_at.astimezone()

    return (
        f"{date.month}. {date.strftime('%B')}",
        date.strftime("%m-%d-%Y")
    )


def get_preview_text(message, embed=None):
    if embed and embed.title:
        return embed.title

    return message.content or "No preview available."


def create_image_preview(source, destination):
    with Image.open(source) as image:
        image.seek(0)
        image = image.convert("RGB")

        image.thumbnail(
            (PREVIEW_WIDTH, PREVIEW_WIDTH)
        )

        image.save(
            destination,
            format="JPEG",
            quality=85
        )


def create_video_preview(source, destination):
    source = Path(source)

    if not source.exists() or source.stat().st_size == 0:
        raise ValueError("Downloaded video file is empty.")

    with av.open(str(source)) as video:
        if not video.streams.video:
            raise ValueError("No video stream found.")

        stream = video.streams.video[0]

        first_frame = None
        selected_frame = None

        for frame in video.decode(stream):
            if first_frame is None:
                first_frame = frame

            if frame.time is not None and frame.time >= 1.0:
                selected_frame = frame
                break

        frame = selected_frame or first_frame

        if frame is None:
            raise ValueError("No frames could be decoded.")

        image = frame.to_image()

        image.thumbnail(
            (PREVIEW_WIDTH, PREVIEW_WIDTH)
        )

        image.save(
            destination,
            format="JPEG",
            quality=85
        )


def image_menu(images, choice_queue, loop):
    if not images:
        loop.call_soon_threadsafe(
            choice_queue.put_nowait,
            None
        )
        return {}, False

    root = tk.Tk()
    root.title("JARPER - Download Review")
    root.geometry("1000x800")
    root.minsize(700, 500)

    current_index = 0
    choices = {}
    cancelled = False

    rename_dialog_open = False

    image_label = tk.Label(
        root,
        text="",
        font=("Arial", 14),
        justify="center",
        wraplength=850,
        takefocus=True
    )

    image_label.pack(
        expand=True,
        fill="both",
        padx=10,
        pady=10
    )

    filename_label = tk.Label(
        root,
        text="",
        font=("Arial", 12, "bold")
    )
    filename_label.pack(pady=5)

    navigation_frame = tk.Frame(root)
    navigation_frame.pack(pady=5)

    tk.Label(
        navigation_frame,
        text="Image:"
    ).pack(side="left", padx=5)

    image_number = tk.StringVar(value="1")

    number_entry = tk.Entry(
        navigation_frame,
        textvariable=image_number,
        width=8,
        justify="center",
        font=("Arial", 11)
    )

    number_entry.pack(side="left", padx=5)

    tk.Label(
        navigation_frame,
        text=f"/ {len(images)}"
    ).pack(side="left", padx=5)

    progress_label = tk.Label(root, text="")
    progress_label.pack(pady=5)

    status_label = tk.Label(
        root,
        text="UNREVIEWED",
        font=("Arial", 12, "bold"),
        fg="gray"
    )
    status_label.pack(pady=5)

    button_frame = tk.Frame(root)
    button_frame.pack(pady=10)

    def display_image():
        image = images[current_index]

        # Update window title with the current media date.
        root.title(
            f"JARPER - Download Review | {image['day']}"
        )

        image_path = image.get("preview")
        media_type = image.get("type", "unknown")

        if image_path and Path(image_path).exists():
            try:
                with Image.open(image_path) as source:
                    frame_image = source.copy()

                frame_image.thumbnail((850, 600))

                photo = ImageTk.PhotoImage(frame_image)

                image_label.configure(
                    image=photo,
                    text=""
                )

                image_label.image = photo

            except Exception as error:
                image_label.configure(
                    image="",
                    text=(
                        "Preview unavailable.\n\n"
                        f"{error}"
                    )
                )

                image_label.image = None

        else:
            preview_text = image.get(
                "text",
                "Preview unavailable."
            )

            if media_type == "audio":
                preview_text = (
                    "AUDIO FILE\n\n"
                    f"{preview_text}"
                )

            elif media_type == "unknown":
                preview_text = (
                    "UNSUPPORTED OR UNKNOWN MEDIA\n\n"
                    f"{preview_text}"
                )

            elif media_type == "video":
                preview_text = (
                    "VIDEO PREVIEW UNAVAILABLE\n\n"
                    f"{preview_text}"
                )

            preview_error = image.get("preview_error")

            if preview_error:
                preview_text += (
                    "\n\nPreview error:\n"
                    f"{preview_error}"
                )

            image_label.configure(
                image="",
                text=preview_text
            )

            image_label.image = None

        image_number.set(str(current_index + 1))

        progress_label.configure(
            text=f"{current_index + 1} / {len(images)}"
        )

        choice = choices.get(current_index)

        if choice == "keep":
            filename_label.configure(
                text=image["filename"]
            )
            status_label.configure(
                text="KEPT",
                fg="green"
            )

        elif choice == "skip":
            filename_label.configure(
                text=image["filename"]
            )
            status_label.configure(
                text="SKIPPED",
                fg="red"
            )

        elif isinstance(choice, tuple) and choice[0] == "rename":
            filename_label.configure(
                text=choice[1]
            )
            status_label.configure(
                text="RENAMED / KEPT",
                fg="green"
            )

        else:
            filename_label.configure(
                text=image["filename"]
            )
            status_label.configure(
                text="UNREVIEWED",
                fg="gray"
            )

    def close_review():
        nonlocal cancelled

        cancelled = True
        root.destroy()

    def finish_review():
        root.destroy()

    def next_image():
        nonlocal current_index

        if current_index < len(images) - 1:
            current_index += 1
            display_image()

    def previous():
        nonlocal current_index

        if current_index > 0:
            current_index -= 1
            display_image()

    def jump_to_image(event=None):
        nonlocal current_index

        try:
            target = int(image_number.get())

        except ValueError:
            status_label.configure(
                text="Enter a valid image number.",
                fg="gray"
            )
            return "break"

        if not 1 <= target <= len(images):
            status_label.configure(
                text=(
                    f"Enter a number between "
                    f"1 and {len(images)}."
                ),
                fg="gray"
            )

            image_number.set(str(current_index + 1))
            return "break"

        current_index = target - 1
        display_image()
        image_label.focus_set()

        return "break"

    def record_choice(choice):
        choices[current_index] = choice

        loop.call_soon_threadsafe(
            choice_queue.put_nowait,
            (current_index, choice)
        )

        display_image()

    def keep():
        record_choice("keep")
        next_image()

    def rename():
        nonlocal rename_dialog_open

        image = images[current_index]

        rename_dialog_open = True

        try:
            new_name = simpledialog.askstring(
                "Rename File",
                "Enter the new filename:",
                initialvalue=Path(image["filename"]).stem,
                parent=root
            )

        finally:
            rename_dialog_open = False

        if new_name:
            new_name = re.sub(
                r'[<>:"/\\|?*]',
                "_",
                new_name
            ).strip()

            if not new_name:
                return

            if not Path(new_name).suffix:
                new_name += Path(image["filename"]).suffix

            # Date prefix with Windows-safe separator.
            new_name = f"{image['day']} - {new_name}"

            record_choice(("rename", new_name))

    def skip():
        record_choice("skip")
        next_image()

    def reset_session():
        confirmed = messagebox.askyesno(
            "Reset Session",
            (
                "Are you sure you want to reset the entire "
                "current download session?\n\n"
                "All files saved during this session will be "
                "deleted, and all current decisions will be undone."
            ),
            parent=root
        )

        if not confirmed:
            return

        choices.clear()

        loop.call_soon_threadsafe(
            choice_queue.put_nowait,
            ("reset_session", None)
        )

        display_image()

    def on_escape(event=None):
        if rename_dialog_open:
            return

        close_review()
        return "break"

    def handle_shortcuts(event):
        if rename_dialog_open:
            return

        if isinstance(
            event.widget,
            (tk.Entry, tk.Text, tk.Spinbox)
        ):
            return

        key = event.keysym.lower()

        if key == "z":
            keep()
            return "break"

        elif key == "x":
            skip()
            return "break"

        elif key == "r":
            rename()
            return "break"

        elif key == "c":
            reset_session()
            return "break"

        elif key == "left":
            previous()
            return "break"

        elif key == "right":
            next_image()
            return "break"

    root.bind_all("<KeyPress>", handle_shortcuts)
    root.bind_all("<Escape>", on_escape)

    number_entry.bind("<Return>", jump_to_image)
    number_entry.bind("<KP_Enter>", jump_to_image)

    root.protocol(
        "WM_DELETE_WINDOW",
        close_review
    )

    tk.Button(
        navigation_frame,
        text="Go",
        width=8,
        command=jump_to_image
    ).pack(side="left", padx=5)

    tk.Button(
        button_frame,
        text="Previous",
        width=12,
        command=previous
    ).pack(side="left", padx=5)

    tk.Button(
        button_frame,
        text="Keep (Z)",
        width=12,
        command=keep
    ).pack(side="left", padx=5)

    tk.Button(
        button_frame,
        text="Rename (R)",
        width=12,
        command=rename
    ).pack(side="left", padx=5)

    tk.Button(
        button_frame,
        text="Skip (X)",
        width=12,
        command=skip
    ).pack(side="left", padx=5)

    tk.Button(
        button_frame,
        text="Reset Session (C)",
        width=16,
        command=reset_session
    ).pack(side="left", padx=5)

    tk.Button(
        button_frame,
        text="Next",
        width=12,
        command=next_image
    ).pack(side="left", padx=5)

    tk.Button(
        button_frame,
        text="Finish",
        width=12,
        command=finish_review
    ).pack(side="left", padx=5)

    display_image()
    root.mainloop()

    loop.call_soon_threadsafe(
        choice_queue.put_nowait,
        None
    )

    return choices, cancelled


def get_message_ids(message_url):
    parts = urlparse(message_url).path.strip("/").split("/")

    if len(parts) < 4 or parts[-3] == "@me":
        raise ValueError(
            f"Invalid or unsupported Discord message URL: {message_url}"
        )

    try:
        return int(parts[-2]), int(parts[-1])
    except ValueError:
        raise ValueError(
            f"Could not parse Discord message URL: {message_url}"
        )


async def refresh_media_url(image):
    message_url = image.get("message_url")

    if not message_url:
        raise ValueError(
            "Cannot refresh media URL: original message URL is missing."
        )

    channel_id, message_id = get_message_ids(message_url)

    channel = client.get_channel(channel_id)

    if channel is None:
        channel = await client.fetch_channel(channel_id)

    message = await channel.fetch_message(message_id)

    old_url = image["url"]

    for attachment in message.attachments:
        if attachment.url == old_url:
            image["url"] = attachment.url
            image["type"] = get_media_type(
                attachment.url,
                attachment.content_type
            )
            return attachment.url

    for embed in message.embeds:
        candidates = []

        if embed.video and embed.video.url:
            candidates.append(embed.video.url)

        if embed.image and embed.image.url:
            candidates.append(embed.image.url)

        if embed.thumbnail and embed.thumbnail.url:
            candidates.append(embed.thumbnail.url)

        if embed.url == image.get("embed_url"):
            if image["type"] == "video" and embed.video and embed.video.url:
                image["url"] = embed.video.url
                return image["url"]

            if embed.image and embed.image.url:
                image["url"] = embed.image.url
                return image["url"]

            if embed.thumbnail and embed.thumbnail.url:
                image["url"] = embed.thumbnail.url
                return image["url"]

        for candidate in candidates:
            if get_media_type(candidate) == image["type"]:
                image["url"] = candidate
                return candidate

    raise ValueError(
        "Could not find a refreshed media URL in the original message."
    )


async def download_image(url, destination):
    try:
        async with client.session.get(url) as response:
            response.raise_for_status()

            content_type = response.headers.get(
                "Content-Type",
                ""
            ).lower()

            if "text/html" in content_type:
                raise ValueError(
                    "URL returned an HTML page instead of a media file."
                )

            with destination.open("wb") as file:
                async for chunk in response.content.iter_chunked(65536):
                    file.write(chunk)

            if destination.stat().st_size == 0:
                raise ValueError("Downloaded file is empty.")

            return content_type

    except Exception:
        destination.unlink(missing_ok=True)
        raise


async def download_with_refresh(image, destination):
    try:
        return await download_image(
            image["url"],
            destination
        )

    except Exception as error:
        if getattr(error, "status", None) != 404:
            raise

        refreshed_url = await refresh_media_url(image)

        return await download_image(
            refreshed_url,
            destination
        )


async def extract_images(channel, interaction):
    start_time = time.perf_counter()

    cleanup_temp_folders()

    hashes = load_image_hashes()

    # Snapshot the original tracking data.
    original_hashes = json.loads(
        json.dumps(hashes)
    )

    saved_hashes = set(hashes["saved"])
    skipped_hashes = set(hashes["skipped"])

    known_hashes = dict(hashes.get("files", {}))

    for image_hash in saved_hashes:
        known_hashes.setdefault(
            image_hash,
            "Previously saved (filename unavailable)"
        )

    for image_hash in skipped_hashes:
        known_hashes.setdefault(
            image_hash,
            "Previously skipped (filename unavailable)"
        )

    original_known_hashes = dict(known_hashes)

    # Tracks the latest decision for each image in this session.
    review_state = {}

    processed = 0
    skipped = 0
    duplicates = 0
    failed = 0
    failed_previews_count = 0
    previously_handled = 0

    failed_files = []
    failed_preview_files = []

    images = []
    unique_images = {}

    with tempfile.TemporaryDirectory(
        prefix=TEMP_PREFIX,
        dir=DOWNLOAD_FOLDER
    ) as temp_folder:

        temp_folder = Path(temp_folder)

        async for message in channel.history(
            limit=None,
            oldest_first=True
        ):
            message_date = message.created_at.astimezone()

            month = (
                f"{message_date.month}. "
                f"{message_date.strftime('%B')}"
            )

            day = message_date.strftime("%m-%d-%Y")

            for attachment in message.attachments:
                media_type = get_media_type(
                    attachment.url,
                    attachment.content_type
                )

                images.append({
                    "url": attachment.url,
                    "message_url": message.jump_url,
                    "embed_url": None,
                    "preview": None,
                    "month": month,
                    "day": day,
                    "filename": get_filename(
                        attachment.url,
                        len(images) + 1,
                        ".bin"
                    ),
                    "type": media_type,
                    "text": get_preview_text(message)
                })

            for embed in message.embeds:
                embed_month, embed_day = get_embed_date(
                    embed,
                    message
                )

                text = get_preview_text(message, embed)

                if embed.video and embed.video.url:
                    media_url = embed.video.url

                    images.append({
                        "url": media_url,
                        "message_url": message.jump_url,
                        "embed_url": embed.url,
                        "preview": None,
                        "month": embed_month,
                        "day": embed_day,
                        "filename": get_filename(
                            media_url,
                            len(images) + 1,
                            ".mp4"
                        ),
                        "type": "video",
                        "text": text
                    })

                elif embed.url:
                    media_type = get_media_type(embed.url)

                    if (
                        media_type == "unknown"
                        and embed.type == "video"
                    ):
                        media_type = "video"

                    if media_type in {"audio", "video"}:
                        images.append({
                            "url": embed.url,
                            "message_url": message.jump_url,
                            "embed_url": embed.url,
                            "preview": None,
                            "month": embed_month,
                            "day": embed_day,
                            "filename": get_filename(
                                embed.url,
                                len(images) + 1,
                                ".mp4" if media_type == "video" else ".mp3"
                            ),
                            "type": media_type,
                            "text": text
                        })

                    elif embed.image and embed.image.url:
                        images.append({
                            "url": embed.image.url,
                            "message_url": message.jump_url,
                            "embed_url": embed.url,
                            "preview": None,
                            "month": embed_month,
                            "day": embed_day,
                            "filename": get_filename(
                                embed.image.url,
                                len(images) + 1
                            ),
                            "type": "image",
                            "text": text
                        })

                    elif embed.thumbnail and embed.thumbnail.url:
                        images.append({
                            "url": embed.thumbnail.url,
                            "message_url": message.jump_url,
                            "embed_url": embed.url,
                            "preview": None,
                            "month": embed_month,
                            "day": embed_day,
                            "filename": get_filename(
                                embed.thumbnail.url,
                                len(images) + 1
                            ),
                            "type": "image",
                            "text": text
                        })

                elif embed.image and embed.image.url:
                    images.append({
                        "url": embed.image.url,
                        "message_url": message.jump_url,
                        "embed_url": embed.url,
                        "preview": None,
                        "month": embed_month,
                        "day": embed_day,
                        "filename": get_filename(
                            embed.image.url,
                            len(images) + 1
                        ),
                        "type": "image",
                        "text": text
                    })

                elif embed.thumbnail and embed.thumbnail.url:
                    images.append({
                        "url": embed.thumbnail.url,
                        "message_url": message.jump_url,
                        "embed_url": embed.url,
                        "preview": None,
                        "month": embed_month,
                        "day": embed_day,
                        "filename": get_filename(
                            embed.thumbnail.url,
                            len(images) + 1
                        ),
                        "type": "image",
                        "text": text
                    })

        for image in images:
            unique_images.setdefault(
                image["url"],
                image
            )

        images = list(unique_images.values())

        semaphore = asyncio.Semaphore(
            PREVIEW_CONCURRENCY
        )

        async def download_preview(index, image):
            source_path = temp_folder / f"source_{index}"
            preview_path = temp_folder / f"preview_{index}.jpg"

            try:
                async with semaphore:
                    content_type = await download_with_refresh(
                        image,
                        source_path
                    )

                    image_hash = get_image_hash(source_path)
                    image["hash"] = image_hash

                    if image_hash in known_hashes:
                        return image, False, True

                    known_hashes[image_hash] = image["filename"]

                    detected_type = get_media_type(
                        "",
                        content_type
                    )

                    if detected_type != "unknown":
                        image["type"] = detected_type

                    extension = get_content_extension(content_type)

                    if extension:
                        image["filename"] = str(
                            Path(image["filename"]).with_suffix(extension)
                        )

                    media_type = image["type"]

                    if media_type == "video":
                        await asyncio.to_thread(
                            create_video_preview,
                            source_path,
                            preview_path
                        )

                    elif media_type == "image":
                        await asyncio.to_thread(
                            create_image_preview,
                            source_path,
                            preview_path
                        )

                    else:
                        image["preview"] = None
                        return image, False, False

                image["preview"] = preview_path

                return image, False, False

            except Exception as error:
                image["preview"] = None
                image["preview_error"] = (
                    f"{type(error).__name__}: {error}"
                )

                failed_preview_files.append(image["filename"])

                return image, True, False

            finally:
                source_path.unlink(missing_ok=True)

        results = await asyncio.gather(*[
            download_preview(index, image)
            for index, image in enumerate(images, start=1)
        ])

        review_images = []

        for image, preview_failed, already_handled in results:
            if preview_failed:
                failed_previews_count += 1

            if already_handled:
                previously_handled += 1
                continue

            review_images.append(image)

        images = review_images

        choices = {}
        cancelled = False

        choice_queue = asyncio.Queue()
        loop = asyncio.get_running_loop()

        async def save_choice(index, choice):
            nonlocal duplicates, failed

            image = images[index]
            state = review_state.get(index)

            full_path = (
                temp_folder /
                f"full_{index}_{image['filename']}"
            )

            try:
                # KEEP / RENAME -> SKIP
                if choice == "skip":
                    if state and state["status"] == "saved":
                        state["path"].unlink(missing_ok=True)

                        image_hash = state["hash"]

                        if image_hash in hashes["saved"]:
                            hashes["saved"].remove(image_hash)

                        saved_hashes.discard(image_hash)

                        if image_hash not in skipped_hashes:
                            hashes["skipped"].append(image_hash)
                            skipped_hashes.add(image_hash)

                        hashes.setdefault("files", {})[
                            image_hash
                        ] = image["filename"]

                        review_state[index] = {
                            "status": "skipped",
                            "hash": image_hash
                        }

                        save_image_hashes(hashes)
                        return

                    if state and state["status"] == "skipped":
                        return

                    image_hash = image.get("hash")

                    if not image_hash:
                        await download_with_refresh(
                            image,
                            full_path
                        )

                        image_hash = get_image_hash(full_path)

                    if (
                        image_hash in saved_hashes
                        or image_hash in skipped_hashes
                    ):
                        duplicates += 1
                        return

                    hashes["skipped"].append(image_hash)
                    skipped_hashes.add(image_hash)

                    hashes.setdefault("files", {})[
                        image_hash
                    ] = image["filename"]

                    review_state[index] = {
                        "status": "skipped",
                        "hash": image_hash
                    }

                    save_image_hashes(hashes)
                    return

                # KEEP / RENAME
                if choice == "keep":
                    filename = (
                        f"{image['day']} - {image['filename']}"
                    )

                elif (
                    isinstance(choice, tuple)
                    and choice[0] == "rename"
                ):
                    filename = choice[1]

                else:
                    return

                # Existing saved file: rename or move it.
                if state and state["status"] == "saved":
                    old_path = state["path"]

                    filename = Path(filename)

                    # Preserve the actual downloaded extension.
                    filename = filename.with_suffix(
                        old_path.suffix
                    )

                    month_folder = (
                        DOWNLOAD_FOLDER / image["month"]
                    )

                    month_folder.mkdir(
                        parents=True,
                        exist_ok=True
                    )

                    destination = month_folder / filename

                    if old_path != destination:
                        destination = make_unique_path(destination)

                        shutil.move(
                            str(old_path),
                            str(destination)
                        )

                    state["path"] = destination

                    hashes.setdefault("files", {})[
                        state["hash"]
                    ] = destination.name

                    save_image_hashes(hashes)
                    return

                # Download a new file.
                content_type = await download_with_refresh(
                    image,
                    full_path
                )

                image_hash = get_image_hash(full_path)

                # If changing from Skip, remove its old skipped record.
                if state and state["status"] == "skipped":
                    if image_hash in hashes["skipped"]:
                        hashes["skipped"].remove(image_hash)

                    skipped_hashes.discard(image_hash)

                elif (
                    image_hash in saved_hashes
                    or image_hash in skipped_hashes
                ):
                    duplicates += 1
                    return

                extension = get_content_extension(content_type)

                if extension:
                    filename = str(
                        Path(filename).with_suffix(extension)
                    )

                elif not Path(filename).suffix:
                    filename += (
                        Path(image["filename"]).suffix or ".bin"
                    )

                month_folder = (
                    DOWNLOAD_FOLDER / image["month"]
                )

                month_folder.mkdir(
                    parents=True,
                    exist_ok=True
                )

                destination = make_unique_path(
                    month_folder / filename
                )

                shutil.move(
                    str(full_path),
                    str(destination)
                )

                hashes["saved"].append(image_hash)
                saved_hashes.add(image_hash)

                hashes.setdefault("files", {})[
                    image_hash
                ] = destination.name

                known_hashes[image_hash] = destination.name

                review_state[index] = {
                    "status": "saved",
                    "hash": image_hash,
                    "path": destination
                }

                save_image_hashes(hashes)

            except Exception as error:
                failed += 1

                failed_files.append(
                    f"{image['filename']} ({error})"
                )

            finally:
                full_path.unlink(missing_ok=True)

        async def reset_current_session():
            # Delete every file saved during this session.
            for state in list(review_state.values()):
                if state["status"] == "saved":
                    state["path"].unlink(missing_ok=True)

            # Restore the original hash data.
            hashes.clear()
            hashes.update(
                json.loads(json.dumps(original_hashes))
            )

            saved_hashes.clear()
            saved_hashes.update(original_hashes["saved"])

            skipped_hashes.clear()
            skipped_hashes.update(original_hashes["skipped"])

            known_hashes.clear()
            known_hashes.update(original_known_hashes)

            # Forget every decision made during this session.
            review_state.clear()

            save_image_hashes(hashes)

        if images:
            review_task = asyncio.create_task(
                asyncio.to_thread(
                    image_menu,
                    images,
                    choice_queue,
                    loop
                )
            )

            while True:
                choice_event = await choice_queue.get()

                if choice_event is None:
                    break

                index, choice = choice_event

                if index == "reset_session":
                    await reset_current_session()
                    continue

                await save_choice(index, choice)

            choices, cancelled = await review_task

        processed = sum(
            state["status"] == "saved"
            for state in review_state.values()
        )

        skipped = sum(
            state["status"] == "skipped"
            for state in review_state.values()
        )

        unreviewed = len(images) - len(review_state)

    save_image_hashes(hashes)

    elapsed = await time_taken(
        time.perf_counter() - start_time
    )

    report = (
        "**Download Finished!**\n"
        f"Processed: **{processed}**\n"
        f"Skipped: **{skipped}**\n"
        f"Duplicates: **{duplicates}**\n"
        f"Previously Handled: **{previously_handled}**\n"
        f"Failed Downloads: **{failed}**\n"
        f"Failed Previews: **{failed_previews_count}**\n"
        f"Unreviewed: **{unreviewed}**\n"
        f"Execution Time: **{elapsed}**\n"
        f"Saved in: `{DOWNLOAD_FOLDER}`"
    )

    if cancelled:
        report += (
            "\n\nReview was **cancelled**. "
            "Remaining files were left unreviewed."
        )

    if failed_files:
        report += (
            "\n\n**Failed Downloads:**\n"
            + "\n".join(
                f"• `{filename}`"
                for filename in failed_files
            )
        )

    if failed_preview_files:
        report += (
            "\n\n**Failed Previews:**\n"
            + "\n".join(
                f"• `{filename}`"
                for filename in failed_preview_files
            )
        )

    if len(report) > 2000:
        report = (
            report[:1900]
            + "\n... (remaining filenames omitted)"
        )

    await interaction.followup.send(
        report,
        ephemeral=True
    )


async def download(interaction):
    await interaction.response.defer(ephemeral=True)

    channel = interaction.channel

    if channel is None:
        await interaction.followup.send("Could not identify the current channel.", ephemeral=True)
        return

    await extract_images(channel, interaction)