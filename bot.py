from __future__ import annotations

import logging
import os
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
PCS_API_URL = os.getenv("PCS_API_URL", "").rstrip("/")
PCS_API_TOKEN = os.getenv("PCS_API_TOKEN", "").strip()
DB_PATH = os.getenv("BOT_DB_PATH", "bot_data.sqlite3")
MAX_PLAYERS = 25
NAME_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("PlayerCHEATSstatsBot")

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db() -> None:
    with db() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS linked_players (
                guild_id INTEGER NOT NULL,
                discord_user_id INTEGER NOT NULL,
                minecraft_name TEXT NOT NULL COLLATE NOCASE,
                created_at TEXT NOT NULL,
                PRIMARY KEY (guild_id, discord_user_id, minecraft_name)
            )
        """)
        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_linked_players_guild
            ON linked_players(guild_id, minecraft_name)
        """)


def save_player(guild_id: int, discord_user_id: int, name: str) -> None:
    with db() as con:
        con.execute(
            """INSERT OR IGNORE INTO linked_players
               (guild_id, discord_user_id, minecraft_name, created_at)
               VALUES (?, ?, ?, ?)""",
            (guild_id, discord_user_id, name, datetime.now(timezone.utc).isoformat()),
        )


def remove_player(guild_id: int, discord_user_id: int, name: str) -> int:
    with db() as con:
        cur = con.execute(
            """DELETE FROM linked_players
               WHERE guild_id=? AND discord_user_id=? AND minecraft_name=? COLLATE NOCASE""",
            (guild_id, discord_user_id, name),
        )
        return cur.rowcount


def list_players(guild_id: int) -> list[str]:
    with db() as con:
        rows = con.execute(
            """SELECT minecraft_name FROM linked_players
               WHERE guild_id=? GROUP BY minecraft_name COLLATE NOCASE
               ORDER BY minecraft_name COLLATE NOCASE LIMIT ?""",
            (guild_id, MAX_PLAYERS),
        ).fetchall()
    return [row["minecraft_name"] for row in rows]


async def fetch_player_stats(name: str) -> dict[str, Any]:
    if not PCS_API_URL:
        raise RuntimeError("PCS_API_URL is not configured. The Minecraft plugin HTTP bridge is not connected yet.")

    headers = {"Accept": "application/json"}
    if PCS_API_TOKEN:
        headers["Authorization"] = f"Bearer {PCS_API_TOKEN}"

    # Contract for the companion HTTP bridge to be added to PlayerCHEATSstats:
    # GET {PCS_API_URL}/api/v1/stats/{minecraft_name}
    timeout = aiohttp.ClientTimeout(total=8)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(
            f"{PCS_API_URL}/api/v1/stats/{name}",
            headers=headers,
        ) as response:
            if response.status == 404:
                raise LookupError(f"No PlayerCHEATSstats profile found for {name}.")
            if response.status in (401, 403):
                raise PermissionError("The bot could not authenticate with the Minecraft server API.")
            response.raise_for_status()
            payload = await response.json(content_type=None)
            if not isinstance(payload, dict):
                raise ValueError("Invalid response from the Minecraft server API.")
            return payload


def make_stats_embed(name: str, data: dict[str, Any]) -> discord.Embed:
    score_data = data.get("score", data)
    if not isinstance(score_data, dict):
        score_data = {}

    score = max(0, min(100, int(score_data.get("score", 0) or 0)))
    confidence = max(0, min(100, int(score_data.get("confidence", 0) or 0)))
    observations = max(0, int(score_data.get("observations", 0) or 0))
    categories = score_data.get("categories", {})
    if not isinstance(categories, dict):
        categories = {}

    color = discord.Color.from_rgb(139, 92, 246)
    if score >= 70:
        color = discord.Color.from_rgb(239, 68, 68)
    elif score >= 40:
        color = discord.Color.from_rgb(245, 158, 11)
    elif score < 20:
        color = discord.Color.from_rgb(34, 197, 94)

    embed = discord.Embed(
        title=f"PlayerCHEATSstats • {name}",
        description="**Podsumowanie profilu gracza**\nWynik jest priorytetem ręcznej weryfikacji, a nie dowodem oszustwa.",
        color=color,
        timestamp=datetime.now(timezone.utc),
    )
    embed.add_field(name="Podejrzenie", value=f"**{score}/100**\n{progress_bar(score)}", inline=True)
    embed.add_field(name="Pewność analizy", value=f"**{confidence}/100**", inline=True)
    embed.add_field(name="Obserwacje", value=f"**{observations:,}**", inline=True)

    category_lines = []
    labels = {
        "MOVEMENT": "Ruch",
        "COMBAT": "Walka",
        "AIM": "Celowanie",
        "INTERACTION": "Interakcje",
        "MINING": "Kopanie",
        "BEHAVIOR": "Zachowanie",
    }
    for key, value in categories.items():
        if not isinstance(value, dict):
            continue
        category_score = max(0, min(100, int(value.get("score", 0) or 0)))
        category_conf = max(0, min(100, int(value.get("confidence", 0) or 0)))
        category_lines.append(
            f"**{labels.get(str(key).upper(), str(key).replace('_', ' ').title())}** — "
            f"{category_score}/100 · pewność {category_conf}%"
        )

    embed.add_field(
        name="Kategorie",
        value="\n".join(category_lines[:6]) if category_lines else "Brak danych kategorii.",
        inline=False,
    )
    updated = score_data.get("calculatedAt") or data.get("updatedAt")
    if updated:
        embed.add_field(name="Ostatnia analiza", value=str(updated), inline=False)
    embed.set_footer(text="PlayerCHEATSstats • Wyniki wymagają oceny administratora")
    return embed


def progress_bar(value: int) -> str:
    filled = round(value / 10)
    return "🟪" * filled + "⬛" * (10 - filled)


class PlayerSelect(discord.ui.Select):
    def __init__(self, names: list[str]):
        options = [
            discord.SelectOption(label=name, value=name, description=f"Wyświetl statystyki {name}")
            for name in names[:MAX_PLAYERS]
        ]
        super().__init__(
            placeholder="Wybierz zapisany nick Minecraft…",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="pcs:select_player",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        if not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message(
                "Nie masz uprawnień do przeglądania statystyk.", ephemeral=True
            )
            return
        name = self.values[0]
        await interaction.response.defer(thinking=True, ephemeral=True)
        try:
            data = await fetch_player_stats(name)
            await interaction.followup.send(embed=make_stats_embed(name, data), ephemeral=True)
        except Exception as exc:
            log.warning("Stats request failed for %s: %s", name, exc)
            await interaction.followup.send(f"Nie udało się pobrać statystyk: {exc}", ephemeral=True)


class StatsPanel(discord.ui.View):
    def __init__(self, names: list[str]):
        super().__init__(timeout=None)
        self.add_item(PlayerSelect(names))


class PlayerStatsBot(commands.Cog):
    def __init__(self, client: commands.Bot):
        self.client = client

    @app_commands.command(name="register", description="Zapisz nick Minecraft powiązany z Twoim Discordem.")
    @app_commands.describe(nick="Twój nick Minecraft (3–16 znaków)")
    async def register(self, interaction: discord.Interaction, nick: str) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message("Ta komenda działa tylko na serwerze Discord.", ephemeral=True)
            return
        nick = nick.strip()
        if not NAME_RE.fullmatch(nick):
            await interaction.response.send_message("Nieprawidłowy nick. Dozwolone: 3–16 liter, cyfr i _.", ephemeral=True)
            return
        save_player(interaction.guild_id, interaction.user.id, nick)
        await interaction.response.send_message(f"Zapisano nick Minecraft: **{discord.utils.escape_markdown(nick)}**.", ephemeral=True)

    @app_commands.command(name="unregister", description="Usuń zapisany nick Minecraft ze swojego konta.")
    @app_commands.describe(nick="Nick do usunięcia")
    async def unregister(self, interaction: discord.Interaction, nick: str) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message("Ta komenda działa tylko na serwerze Discord.", ephemeral=True)
            return
        removed = remove_player(interaction.guild_id, interaction.user.id, nick.strip())
        await interaction.response.send_message(
            "Usunięto zapisany nick." if removed else "Nie znaleziono takiego zapisanego nicku.",
            ephemeral=True,
        )

    @app_commands.command(name="stats", description="Wyślij panel statystyk PlayerCHEATSstats na wybrany kanał.")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(channel="Kanał, na którym ma pojawić się panel wyboru gracza")
    async def stats(self, interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        if interaction.guild_id is None:
            await interaction.response.send_message("Ta komenda działa tylko na serwerze Discord.", ephemeral=True)
            return
        names = list_players(interaction.guild_id)
        if not names:
            await interaction.response.send_message(
                "Nie ma jeszcze zapisanych nicków. Użytkownicy mogą dodać swój nick komendą /register.",
                ephemeral=True,
            )
            return
        if not channel.permissions_for(interaction.guild.me).send_messages:
            await interaction.response.send_message("Bot nie ma uprawnień do wysyłania wiadomości na tym kanale.", ephemeral=True)
            return
        embed = discord.Embed(
            title="⛏ PlayerCHEATSstats",
            description=(
                "Wybierz gracza z listy poniżej, aby otworzyć jego panel statystyk.\n\n"
                "Dane pochodzą z serwera Minecraft i są widoczne tylko dla osób z uprawnieniem "
                "**Zarządzanie serwerem**."
            ),
            color=discord.Color.from_rgb(124, 58, 237),
        )
        embed.add_field(name="Zapisani gracze", value=f"**{len(names)}**", inline=True)
        embed.add_field(name="System", value="PlayerCHEATSstats", inline=True)
        embed.set_footer(text="Wynik analizy nie jest dowodem naruszenia zasad.")
        try:
            await channel.send(embed=embed, view=StatsPanel(names))
            await interaction.response.send_message(f"Panel wysłany na {channel.mention}.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("Bot nie ma dostępu do tego kanału.", ephemeral=True)


async def setup_commands() -> None:
    await bot.add_cog(PlayerStatsBot(bot))
    if os.getenv("GUILD_ID"):
        guild = discord.Object(id=int(os.environ["GUILD_ID"]))
        bot.tree.copy_global_to(guild=guild)
        await bot.tree.sync(guild=guild)
    else:
        await bot.tree.sync()


@bot.event
async def on_ready() -> None:
    log.info("Logged in as %s (ID: %s)", bot.user, bot.user.id if bot.user else "unknown")


async def main() -> None:
    if not TOKEN:
        raise SystemExit("Missing DISCORD_TOKEN. Copy .env.example to .env and fill it in.")
    init_db()
    async with bot:
        await setup_commands()
        await bot.start(TOKEN)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
