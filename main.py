import os
import discord
from discord.ext import commands
from discord import app_commands
from dotenv import load_dotenv
import yt_dlp
import logging
import asyncio
from collections import deque

load_dotenv()
token = os.getenv("DISCORD_TOKEN")

SONG_QUEUE = {}

async def search_ytdlp_async(query, ydl_options):
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, lambda: _extract(query, ydl_options))

def _extract(query, ydl_options):
    with yt_dlp.YoutubeDL(ydl_options) as ydl:
        return ydl.extract_info(query, download=False)
    
intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="$", intents=intents)

@bot.event
async def on_ready():
    guild = discord.Object(id=1402645557096353913)  # replace with your test server ID for faster syncs
    await bot.tree.sync(guild=guild)
    print(f"{bot.user.name} is online!.")

@bot.tree.command(name="play", description="Play a song or add it to the queue.")
@app_commands.describe(song_query="Search Query")
async def play(interaction: discord.Interaction, song_query: str):
    await interaction.response.defer()

    voice_channel = interaction.user.voice.channel
    if voice_channel is None:
        await interaction.followup.send("You need to be in a voice channel to use this commmand", ephemeral=True)
        return

    voice_client = interaction.guild.voice_client

    if voice_client is None:
        voice_client = await voice_channel.connect()
    elif voice_channel != voice_client.channel:
        await voice_client.move_to(voice_channel)

    ydl_options = {
        "format" : "bestaudio[abr<=96]/bestaudio",
        "noplaylist" : True,
        "youtube_include_dash_manifest" : False,
        "youtube_include_hls_manifest" : False,
    }

    query = "ytsearch1:" + song_query
    results = await search_ytdlp_async(query, ydl_options)
    tracks = results.get("entries", [])

    if tracks is None:
        await interaction.followup.reply("No results found.", ephemeral=True)
        return
    
    first_track = tracks[0]
    audio_url = first_track["url"]
    title = first_track.get("title", "Untitled")

    guild_id = str(interaction.guild.id)
    if SONG_QUEUE.get(guild_id) is None:
        SONG_QUEUE[guild_id] = deque()


    SONG_QUEUE[guild_id].append((audio_url, title))

    if voice_client.is_playing():
        await interaction.followup.send(f"Added to queue: **{title}**")
    else:
        await interaction.followup.send(f"Now playing: **{title}**")
        await play_next_song(voice_client, guild_id, interaction.channel)

@bot.tree.command(name="skip", description="Skip the current song.")
async def skip(interaction: discord.Interaction):
    if interaction.guild.voice_client and (interaction.voice.client.is_playing() or interaction.voice.client.is_paused()):
        interaction.guild.voice_client.stop()
        await interaction.response.send_message("Skipped the current song.")
    else:
        await interaction.responde.send_message("No song is currently playing.", ephemeral=True)

@bot.tree.command(name="pause", description="Pause the current song.")
async def pause(interaction: discord.Interaction):
    voice_client = interaction.guild.voice_client
    
    if voice_client is None:
        return await interaction.response.send_message("Not connected to a voice channel.", ephemeral=True)
    
    if not voice_client.is_playing():
        return await interaction.response.send_message("No song is currently playing.")
    
    voice_client.pause()
    await interaction.response.send_message("Paused the current song.", ephemeral=True)


@bot.tree.command(name="resume", description="Resume the paused song.")
async def resume(interaction: discord.Interaction):
    voice_client = interaction.guild.voice_client

    if voice_client is None:
        return await interaction.response.send_message("Not connected to a voice channel.", ephemeral=True)
    
    if not voice_client.is_paused():
        return await interaction.response.send_message("No song is currently paused.", ephemeral=True)
    
    voice_client.resume()
    await interaction.response.send_message("Resumed the current song.", ephemeral=True)

@bot.tree.command(name="stop", description="Stop the current song and clear the queue.")
async def stop(interaction: discord.Interaction):
    await interaction.response.defer()
    voice_client = interaction.guild.voice_client

    if not voice_client or not voice_client.is_connected():
        await interaction.followup.send_message("Not connected to a voice channel.", ephemeral=True)
        return
    
    guild_id_str =  str(interaction.guild.id)
    if guild_id_str in SONG_QUEUE:
        SONG_QUEUE[guild_id_str].clear()

    if voice_client.is_playing() or voice_client.is_paused():
        voice_client.stop()

    await interaction.followup.send("Disconnected from the voice channel.", ephemeral=True)

    await voice_client.disconnect()


@bot.tree.command(name="queue", description="View the current song queue.")
async def queue(interaction: discord.Interaction):
    guild_id = str(interaction.guild.id)
    if guild_id not in SONG_QUEUE or not SONG_QUEUE[guild_id]:
        await interaction.response.send_message("The queue is empty.", ephemeral=True)
        return

    queue_list = "\n".join(f"{i+1}. {title}" for i, (_, title) in enumerate(SONG_QUEUE[guild_id]))
    await interaction.response.send_message(f"Current Queue:\n{queue_list}", ephemeral=True)

async def play_next_song(voice_client, guild_id, channel):
    if SONG_QUEUE[guild_id]:
        audio_url, title = SONG_QUEUE[guild_id].popleft()

        ffmpeg_options = {
            "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
            "options": "-vn"
        }

        source = discord.FFmpegPCMAudio(audio_url, **ffmpeg_options, executable="bin/ffmpeg/ffmpeg.exe")

        def after_play(error):
            if error:
                print(f"Error playing audio: {error}")
            asyncio.run_coroutine_threadsafe(play_next_song(voice_client, guild_id, channel), bot.loop)

        voice_client.play(source, after=after_play)

        asyncio.create_task(channel.send(f"Now playing: **{title}**"))
    else:
        await channel.send("No more songs in the queue.")
        await voice_client.disconnect()

# aaaa
        
bot.run(token)