import os
import sqlite3
import time
import asyncio
import random
from datetime import datetime, timezone

import discord
from discord.ext import commands, tasks


# ==========================================
# CONFIGURATION
# ==========================================

TOKEN = os.getenv("DISCORD_TOKEN")

if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN is not configured")

# Keyword pings are checked in every server text channel.

# Player Finder destination channel
FINDER_CHANNEL_ID = 1577737923971911762

# SQLite database
DATABASE_PATH = os.getenv("DATABASE_PATH", "gaming_bot.db")

# Player request duration: 30 minutes
REQUEST_DURATION = 30 * 60

# Economy and XP settings
STARTING_COINS = 100
DAILY_MIN_COINS = 50
DAILY_MAX_COINS = 100
XP_MESSAGE_COOLDOWN = 60
XP_MIN_PER_MESSAGE = 5
XP_MAX_PER_MESSAGE = 15

# Shop rarity prices (all prices are in Yukos).
RARITY_PRICES = {"Common": 400, "Rare": 1000, "Epic": 3500, "Mythic": 7500, "Legendary": 12000}

# IDs are permanent: users keep their purchases in SQLite across restarts.
SHOP_ITEMS = {}
def add_shop_item(item_id, name, category, rarity, item_type="collectible", title=None):
    SHOP_ITEMS[item_id] = {
        "name": name, "category": category, "rarity": rarity,
        "price": RARITY_PRICES.get(rarity), "type": item_type, "title": title
    }

# Anime plushies: each character belongs to their own anime category.
_anime = [
    ("Quintessential Quintuplets", ["Ichika Nakano", "Nino Nakano", "Miku Nakano", "Yotsuba Nakano", "Itsuki Nakano"], "Rare"),
    ("The Fragrant Flower", ["Kaoruko Waguri"], "Rare"),
    ("Blue Box", ["Chinatsu Kano", "Hina Chono"], "Mythic"),
    ("The Ramparts of Ice", ["Koyuki Hikawa", "Miki Azuma"], "Mythic"),
    ("My Dress-Up Darling", ["Marin Kitagawa"], "Rare"),
    ("Alya Sometimes Hides Her Feelings in Russian", ["Alya Mikhailovna Kujou", "Masha", "Yuki Suou"], "Rare"),
    ("Bunny Girl Senpai", ["Mai Sakurajima"], "Epic"),
    ("I Made Friends with the Second Prettiest Girl in My Class", ["Umi Asanagi"], "Epic"),
    ("Darling in the FranXX", ["Zero Two"], "Epic"),
    ("Chainsaw Man", ["Reze", "Power", "Makima"], "Legendary"),
]
for anime, characters, rarity in _anime:
    for character in characters:
        add_shop_item(f"AP-{len(SHOP_ITEMS)+1:02d}", character, f"Anime Plushies / {anime}", rarity)

# Poetic quotes.
_quotes = [
    ("Your future is brilliant, until when they turn off the lights.", "Rare"),
    ("The wise man acts like a fool to not receive work.", "Epic"),
    ("If she leaves you for another, there's always her mother.", "Mythic"),
    ("Nobody can use you if you were useless.", "Mythic"),
    ("Don't give up on your dreams, continue sleeping.", "Epic"),
    ("Climb into a mountain and pee on your enemies.", "Legendary"),
    ("A monster under the bed doesn't scare you if you don't have one.", "Rare"),
    ("If you fall climbing to a horse 7 times, buy a new horse.", "Rare"),
    ("Don't run to success, he may notice you coming.", "Rare"),
    ("Don't do today what you can do next year.", "Epic"),
]
for i, (quote, rarity) in enumerate(_quotes, 1):
    add_shop_item(f"PQ-{i:02d}", quote, "Poetic Quotes", rarity)

# Brainrot memes. Two entries are deliberately unavailable until their rarity is chosen.
_brainrot = [
    ("Meme SON", "Epic"), ("Tsundere", "Epic"),
    ("My Mom Is Kinda Homeless (Speed's Live)", "Rare"),
    ("Pedroski Dictador", "Legendary"), ("Juan Carlos 0/11 (Brawl Stars)", "Epic"),
    ("FalleN Rush B Tactic (CS2)", None), ("Partryk", "Rare"),
    ("Sneaky Golem in the Pocket (Clash Royale)", None),
    ("Stay in Character (Backrooms Movie)", "Mythic"),
    ("He Sacrifices the Rooooook (GothamChess)", "Mythic"),
]
for i, (name, rarity) in enumerate(_brainrot, 1):
    add_shop_item(f"BM-{i:02d}", name, "Brainrot Memes", rarity)

# People collectibles.
_people = [("Pedroski", "Legendary"), ("Rudo", "Legendary"), ("Bonza", "Mythic"),
           ("CravoMan", "Epic"), ("Dyns", "Mythic"), ("OLeanBS", "Epic"), ("Rafadasgomax", "Epic")]
for i, (name, rarity) in enumerate(_people, 1):
    add_shop_item(f"PE-{i:02d}", name, "People", rarity)

# Profile titles are a separate shop category.
_titles = [
    ("Peak Existence", "Legendary"), ("Untouchable Aura", "Epic"),
    ("The Original", "Mythic"), ("Walking Red Flag", "Common"),
    ("CEO of Overthinking", "Epic"), ("The GC Problem", "Common"),
    ("WiFi Addict", "Common"), ("Born Different", "Rare"),
    ("Living Legend", "Epic"), ("Crowned in Chaos", "Common"),
    ("Beautiful Disaster", "Common"), ("WiFi's Chosen One", "Rare"),
    ("Unpaid Main Character", "Rare"), ("Brainrot Overlord", "Common"),
    ("Heaven's Favorite", "Mythic"),
]
# Common titles have no price tier yet; keep them unavailable rather than inventing a price.
for i, (name, rarity) in enumerate(_titles, 1):
    add_shop_item(f"TI-{i:02d}", name, "Titles", rarity, "title", name)



# ==========================================
# GAME ROLES
# ==========================================

GAME_ROLES = {
    "brawl stars": 1579942013552304138,
    "fortnite": 1579942840958459966,
    "counter-strike": 1579942274681536532,
    "roblox": 1579942116480516286,
    "rocket league": 1579942794284240986,
    "valorant": 1579942334794174564,
    "minecraft": 1579942525765156925,
    "among us": 1579942390217711798,
    "chess.com": 1580700393325994065
}


# ==========================================
# GAME KEYWORDS
# ==========================================

GAME_KEYWORDS = {
    "brawl stars": ["brawl stars", "brawl"],
    "fortnite": ["fortnite", "v-bucks", "battle royale", "reload"],
    "counter-strike": ["counter-strike 2", "cs2", "faceit", "premier"],
    "roblox": ["roblox", "robux"],
    "rocket league": ["rocket league"],
    "valorant": ["valorant", "operation nightfall"],
    "minecraft": ["minecraft", "java", "bedrock", "marketplace"],
    "among us": ["among us", "crewmates"],
    "chess.com": ["chess.com", "brilliant", "blitz", "rapid", "bullet"]
}


# ==========================================
# DISCORD BOT SETUP
# ==========================================

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    help_command=None
)


# ==========================================
# SQLITE DATABASE
# ==========================================

def get_database():

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    return connection


def initialize_database():

    connection = get_database()

    try:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS player_requests (
                message_id INTEGER PRIMARY KEY,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                author_id INTEGER NOT NULL,
                game TEXT NOT NULL,
                players INTEGER NOT NULL,
                description TEXT,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'active'
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS player_interests (
                request_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                PRIMARY KEY (request_id, user_id)
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_player_author_status
            ON player_requests (author_id, status)
        """)


        connection.execute("""
            CREATE TABLE IF NOT EXISTS economy_users (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                coins INTEGER NOT NULL DEFAULT 100,
                xp INTEGER NOT NULL DEFAULT 0,
                last_daily REAL NOT NULL DEFAULT 0,
                daily_streak INTEGER NOT NULL DEFAULT 0,
                total_spent INTEGER NOT NULL DEFAULT 0,
                total_purchases INTEGER NOT NULL DEFAULT 0,
                last_xp_at REAL NOT NULL DEFAULT 0,
                profile_title TEXT,
                PRIMARY KEY (guild_id, user_id)
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS economy_transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                amount INTEGER NOT NULL,
                transaction_type TEXT NOT NULL,
                description TEXT NOT NULL,
                related_user_id INTEGER,
                created_at REAL NOT NULL
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_transactions_user
            ON economy_transactions (guild_id, user_id, created_at)
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS user_collection (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                item_id TEXT NOT NULL,
                purchased_at REAL NOT NULL,
                PRIMARY KEY (guild_id, user_id, item_id)
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS user_achievements (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                achievement_key TEXT NOT NULL,
                unlocked_at REAL NOT NULL,
                PRIMARY KEY (guild_id, user_id, achievement_key)
            )
        """)

        connection.commit()

    finally:
        connection.close()


def get_active_request(author_id):

    connection = get_database()

    try:

        result = connection.execute("""
            SELECT *
            FROM player_requests
            WHERE author_id = ?
            AND status = 'active'
            AND expires_at > ?
            LIMIT 1
        """, (author_id, time.time())).fetchone()

        return dict(result) if result else None

    finally:
        connection.close()


def get_request(message_id):

    connection = get_database()

    try:

        result = connection.execute("""
            SELECT *
            FROM player_requests
            WHERE message_id = ?
        """, (message_id,)).fetchone()

        return dict(result) if result else None

    finally:
        connection.close()


def save_request(
    message_id,
    guild_id,
    channel_id,
    author_id,
    game,
    players,
    description
):

    now = time.time()

    connection = get_database()

    try:

        connection.execute("""
            INSERT INTO player_requests (
                message_id,
                guild_id,
                channel_id,
                author_id,
                game,
                players,
                description,
                created_at,
                expires_at,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active')
        """, (
            message_id,
            guild_id,
            channel_id,
            author_id,
            game,
            players,
            description,
            now,
            now + REQUEST_DURATION
        ))

        connection.commit()

    finally:
        connection.close()


def toggle_interest(message_id, user_id):

    connection = get_database()

    try:

        connection.execute("BEGIN IMMEDIATE")

        request = connection.execute("""
            SELECT status, expires_at
            FROM player_requests
            WHERE message_id = ?
        """, (message_id,)).fetchone()

        if not request:
            connection.rollback()
            return None, 0

        if request["status"] != "active":
            connection.rollback()
            return None, 0

        if request["expires_at"] <= time.time():
            connection.rollback()
            return None, 0

        existing = connection.execute("""
            SELECT 1
            FROM player_interests
            WHERE request_id = ?
            AND user_id = ?
        """, (message_id, user_id)).fetchone()

        if existing:

            connection.execute("""
                DELETE FROM player_interests
                WHERE request_id = ?
                AND user_id = ?
            """, (message_id, user_id))

            interested = False

        else:

            connection.execute("""
                INSERT INTO player_interests (
                    request_id,
                    user_id
                )
                VALUES (?, ?)
            """, (message_id, user_id))

            interested = True

        count = connection.execute("""
            SELECT COUNT(*)
            FROM player_interests
            WHERE request_id = ?
        """, (message_id,)).fetchone()[0]

        connection.commit()

        return interested, count

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def get_interest_count(message_id):

    connection = get_database()

    try:

        count = connection.execute("""
            SELECT COUNT(*)
            FROM player_interests
            WHERE request_id = ?
        """, (message_id,)).fetchone()[0]

        return count

    finally:
        connection.close()


def cancel_request(message_id):

    connection = get_database()

    try:

        connection.execute("""
            UPDATE player_requests
            SET status = 'cancelled'
            WHERE message_id = ?
            AND status = 'active'
        """, (message_id,))

        connection.commit()

    finally:
        connection.close()


def expire_old_requests():

    connection = get_database()

    try:

        expired = connection.execute("""
            SELECT *
            FROM player_requests
            WHERE status = 'active'
            AND expires_at <= ?
        """, (time.time(),)).fetchall()

        connection.execute("""
            UPDATE player_requests
            SET status = 'expired'
            WHERE status = 'active'
            AND expires_at <= ?
        """, (time.time(),))

        connection.commit()

        return [dict(row) for row in expired]

    finally:
        connection.close()



# ==========================================
# ECONOMY AND XP DATABASE HELPERS
# ==========================================

def ensure_economy_user(guild_id, user_id):
    connection = get_database()
    try:
        connection.execute("""
            INSERT OR IGNORE INTO economy_users (guild_id, user_id, coins)
            VALUES (?, ?, ?)
        """, (guild_id, user_id, STARTING_COINS))
        connection.commit()
        row = connection.execute("""
            SELECT * FROM economy_users
            WHERE guild_id = ? AND user_id = ?
        """, (guild_id, user_id)).fetchone()
        return dict(row)
    finally:
        connection.close()


def get_level(xp):
    level = 0
    while xp >= 100 * (level + 1) ** 2:
        level += 1
    return level


def add_transaction(guild_id, user_id, amount, transaction_type,
                    description, related_user_id=None, connection=None):
    own_connection = connection is None
    if own_connection:
        connection = get_database()
    try:
        connection.execute("""
            INSERT INTO economy_transactions (
                guild_id, user_id, amount, transaction_type,
                description, related_user_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            guild_id, user_id, amount, transaction_type,
            description, related_user_id, time.time()
        ))
        if own_connection:
            connection.commit()
    finally:
        if own_connection:
            connection.close()


def unlock_achievement(guild_id, user_id, key):
    connection = get_database()
    try:
        cursor = connection.execute("""
            INSERT OR IGNORE INTO user_achievements
            (guild_id, user_id, achievement_key, unlocked_at)
            VALUES (?, ?, ?, ?)
        """, (guild_id, user_id, key, time.time()))
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def check_economy_achievements(guild_id, user_id):
    user = ensure_economy_user(guild_id, user_id)
    checks = [
        (user["coins"] >= 1000, "rich_player"),
        (user["total_spent"] >= 5000, "big_spender"),
        (user["daily_streak"] >= 7, "loyal_member"),
        (get_level(user["xp"]) >= 10, "level_10"),
        (get_level(user["xp"]) >= 25, "veteran"),
        (user["total_purchases"] >= 5, "collector"),
    ]
    newly_unlocked = []
    for condition, key in checks:
        if condition and unlock_achievement(guild_id, user_id, key):
            newly_unlocked.append(key)
    return newly_unlocked


initialize_database()


# ==========================================
# PLAYER FINDER EMBED

# ==========================================

def create_request_embed(
    author_id,
    game,
    players,
    description,
    interested_count=0
):

    embed = discord.Embed(
        title="🎮 New Player Request!",
        color=discord.Color.blurple()
    )

    embed.add_field(
        name="Player",
        value=f"<@{author_id}>",
        inline=False
    )

    embed.add_field(
        name="Game",
        value=game.title(),
        inline=True
    )

    embed.add_field(
        name="Players Needed",
        value=str(players),
        inline=True
    )

    embed.add_field(
        name="Interested Players",
        value=str(interested_count),
        inline=True
    )

    embed.add_field(
        name="Description",
        value=description,
        inline=False
    )

    embed.set_footer(
        text="Click I'm Interested if you want to play!"
    )

    return embed


# ==========================================
# PLAYER FINDER BUTTONS
# ==========================================

class PlayerFinderView(discord.ui.View):

    def __init__(self, disabled=False):

        super().__init__(timeout=None)

        for item in self.children:
            item.disabled = disabled

    @discord.ui.button(
        label="I'm Interested",
        emoji="🎮",
        style=discord.ButtonStyle.success,
        custom_id="playerfinder:interested"
    )
    async def interested_button(self, interaction, button):

        request = get_request(interaction.message.id)

        if not request or request["status"] != "active":

            await interaction.response.send_message(
                "This player request is no longer active.",
                ephemeral=True
            )
            return

        if request["expires_at"] <= time.time():

            await interaction.response.send_message(
                "This player request has expired.",
                ephemeral=True
            )
            return

        if interaction.user.id == request["author_id"]:

            await interaction.response.send_message(
                "You cannot join your own request!",
                ephemeral=True
            )
            return

        interested, count = toggle_interest(
            interaction.message.id,
            interaction.user.id
        )

        if interested is None:

            await interaction.response.send_message(
                "This request is no longer available.",
                ephemeral=True
            )
            return

        embed = discord.Embed.from_dict(
            interaction.message.embeds[0].to_dict()
        )

        embed.set_field_at(
            3,
            name="Interested Players",
            value=str(count),
            inline=True
        )

        await interaction.response.edit_message(
            embed=embed,
            view=PlayerFinderView()
        )

        if interested:
            message = "You have joined the interested players list!"
        else:
            message = "You have removed your interest."

        await interaction.followup.send(
            message,
            ephemeral=True
        )

    @discord.ui.button(
        label="Cancel Request",
        emoji="❌",
        style=discord.ButtonStyle.danger,
        custom_id="playerfinder:cancel"
    )
    async def cancel_button(self, interaction, button):

        request = get_request(interaction.message.id)

        if not request or request["status"] != "active":

            await interaction.response.send_message(
                "This request is no longer active.",
                ephemeral=True
            )
            return

        if interaction.user.id != request["author_id"]:

            await interaction.response.send_message(
                "Only the request creator can cancel it!",
                ephemeral=True
            )
            return

        cancel_request(interaction.message.id)

        embed = discord.Embed(
            title="❌ Player Request Cancelled",
            description="The creator cancelled this request.",
            color=discord.Color.red()
        )

        await interaction.response.edit_message(
            embed=embed,
            view=PlayerFinderView(disabled=True)
        )


# ==========================================
# EXPIRE OLD PLAYER REQUESTS
# ==========================================

async def close_expired_message(request):

    try:

        channel = bot.get_channel(request["channel_id"])

        if channel is None:
            channel = await bot.fetch_channel(
                request["channel_id"]
            )

        message = await channel.fetch_message(
            request["message_id"]
        )

        embed = discord.Embed(
            title="⏰ Player Request Expired",
            description="This player request is no longer active.",
            color=discord.Color.orange()
        )

        await message.edit(
            embed=embed,
            view=PlayerFinderView(disabled=True)
        )

    except (
        discord.NotFound,
        discord.Forbidden,
        discord.HTTPException
    ):
        pass


@tasks.loop(seconds=60)
async def expire_player_requests():

    expired = expire_old_requests()

    for request in expired:
        await close_expired_message(request)


# ==========================================
# BOT READY
# ==========================================

@bot.event
async def on_ready():

    print(f"Bot online: {bot.user}")
    print("Waiting for new messages...")

    if not getattr(bot, "player_finder_view_registered", False):

        bot.add_view(PlayerFinderView())
        bot.player_finder_view_registered = True

    # Recover expired requests after a restart
    expired = expire_old_requests()

    for request in expired:
        await close_expired_message(request)

    if not expire_player_requests.is_running():
        expire_player_requests.start()


# ==========================================
# ORIGINAL KEYWORD PING SYSTEM
# ==========================================

@bot.event
async def on_message(message):

    # Ignore bots and webhooks for automatic game-role pings, but always
    # process normal user commands below.
    if (
        not message.author.bot
        and not message.webhook_id
        and message.guild is not None
    ):
        # casefold() makes matching independent of uppercase/lowercase.
        # Search both normal message text and text inside embeds.
        content = message.content.casefold()

        for embed in message.embeds:
            content += " " + (embed.title or "").casefold()
            content += " " + (embed.description or "").casefold()

            for field in embed.fields:
                content += " " + field.name.casefold()
                content += " " + field.value.casefold()

        # Check every game's keywords independently. A message can ping
        # more than one game role if it mentions more than one game.
        for game, keywords in GAME_KEYWORDS.items():
            if any(keyword.casefold() in content for keyword in keywords):
                role = message.guild.get_role(GAME_ROLES[game])
                if role:
                    await message.channel.send(
                        role.mention,
                        allowed_mentions=discord.AllowedMentions(
                            roles=True,
                            everyone=False
                        )
                    )

    # Commands work in every channel where the bot can read and reply.
    await bot.process_commands(message)


# ==========================================
# HELP COMMAND
# ==========================================

@bot.command(name="help")
async def help_command(ctx):

    embed = discord.Embed(
        title="🎮 Gaming Bot - Commands",
        description="Here are the available commands:",
        color=discord.Color.blurple()
    )

    embed.add_field(
        name="General",
        value=(
            "`!help` - Show all commands\n"
            "`!games` - Show available games\n"
            "`!ping` - Check bot latency\n"
            "`!profile [member]` - View a profile\n"
            "`!userinfo [member]` - View user information\n"
            "`!serverinfo` - View server information"
        ),
        inline=False
    )

    embed.add_field(
        name="Gaming",
        value=(
            "`!find` - Find players\n"
            "`!tournament` - Tournament management (staff only, coming soon)"
        ),
        inline=False
    )

    embed.add_field(
        name="Moderation - Staff Only",
        value=(
            "`!warn` - Warn a member\n"
            "`!clear` - Clear messages\n"
            "`!kick` - Kick a member\n"
            "`!ban` - Ban a member"
        ),
        inline=False
    )

    embed.add_field(
        name="Economy and XP",
        value=(
            "`!balance [member]` - Check Yukos\n"
            "`!dailyyukos` - Claim 50-100 Yukos every 24 hours\n"
            "`!transfer @member amount [reason]` - Admins only\n"
            "`!shop [category]` - View shop categories/items\n"
            "`!buy item_id` - Buy a shop item\n"
            "`!collection [member]` - View owned collectibles\n"
            "`!transactions [member]` - View transaction history\n"
            "`!rank [member]` - View XP and level\n"
            "`!leaderboard` - View XP rankings\n"
            "`!achievements [member]` - View achievements"
        ),
        inline=False
    )

    embed.set_footer(
        text="Gaming Bot | Community"
    )

    await ctx.send(embed=embed)


# ==========================================
# GAMES COMMAND
# ==========================================

@bot.command(name="games")
async def games_command(ctx):

    description = ""

    for game, role_id in GAME_ROLES.items():

        role = ctx.guild.get_role(role_id)

        if role:
            description += f"🎮 **{game.title()}** - {role.mention}\n"
        else:
            description += f"🎮 **{game.title()}** - Role not found\n"

    embed = discord.Embed(
        title="🎮 Available Games",
        description=description,
        color=discord.Color.blurple()
    )

    await ctx.send(
        embed=embed,
        allowed_mentions=discord.AllowedMentions.none()
    )


# ==========================================
# PING COMMAND
# ==========================================

@bot.command(name="ping")
async def ping_command(ctx):

    latency = round(bot.latency * 1000)

    await ctx.send(
        f"Pong! Latency: {latency}ms"
    )


# ==========================================
# PROFILE COMMAND
# ==========================================

@bot.command(
    name="profile",
    aliases=["userinfo"]
)
async def profile_command(
    ctx,
    member: discord.Member = None
):

    member = member or ctx.author

    embed = discord.Embed(
        title=f"👤 {member.display_name}'s Profile",
        color=discord.Color.blurple()
    )

    embed.set_thumbnail(
        url=member.display_avatar.url
    )

    embed.add_field(
        name="Username",
        value=member.name,
        inline=True
    )

    embed.add_field(
        name="User ID",
        value=str(member.id),
        inline=True
    )

    economy_user = ensure_economy_user(ctx.guild.id, member.id)
    embed.add_field(name="Yukos", value=f"{economy_user['coins']:,}", inline=True)
    embed.add_field(name="Level", value=str(get_level(economy_user["xp"])), inline=True)
    if economy_user["profile_title"]:
        embed.add_field(name="Title", value=economy_user["profile_title"], inline=True)

    embed.add_field(
        name="Account Created",
        value=discord.utils.format_dt(
            member.created_at,
            style="D"
        ),
        inline=False
    )

    if member.joined_at:

        embed.add_field(
            name="Joined Server",
            value=discord.utils.format_dt(
                member.joined_at,
                style="D"
            ),
            inline=False
        )

    roles = [
        role.mention
        for role in member.roles
        if role != ctx.guild.default_role
    ]

    embed.add_field(
        name=f"Roles ({len(roles)})",
        value=", ".join(roles) if roles else "No roles",
        inline=False
    )

    await ctx.send(
        embed=embed,
        allowed_mentions=discord.AllowedMentions.none()
    )


# ==========================================
# SERVER INFO COMMAND
# ==========================================

@bot.command(name="serverinfo")
async def serverinfo_command(ctx):

    guild = ctx.guild

    embed = discord.Embed(
        title=f"📊 {guild.name}",
        color=discord.Color.blurple()
    )

    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)

    embed.add_field(
        name="Members",
        value=str(guild.member_count),
        inline=True
    )

    embed.add_field(
        name="Channels",
        value=str(len(guild.channels)),
        inline=True
    )

    embed.add_field(
        name="Roles",
        value=str(len(guild.roles)),
        inline=True
    )

    embed.add_field(
        name="Created",
        value=discord.utils.format_dt(
            guild.created_at,
            style="D"
        ),
        inline=False
    )

    await ctx.send(embed=embed)


# ==========================================
# STATS COMMAND
# ==========================================

@bot.command(name="stats")
async def stats_command(ctx):

    guild = ctx.guild

    embed = discord.Embed(
        title=f"📊 {guild.name} - Server Statistics",
        color=discord.Color.blurple()
    )

    embed.add_field(
        name="Members",
        value=str(guild.member_count),
        inline=True
    )

    embed.add_field(
        name="Text Channels",
        value=str(len(guild.text_channels)),
        inline=True
    )

    embed.add_field(
        name="Voice Channels",
        value=str(len(guild.voice_channels)),
        inline=True
    )

    embed.add_field(
        name="Roles",
        value=str(len(guild.roles)),
        inline=True
    )

    await ctx.send(embed=embed)


# ==========================================
# WARN COMMAND - STAFF ONLY
# ==========================================

@bot.command(name="warn")
@commands.has_permissions(manage_messages=True)
async def warn_command(
    ctx,
    member: discord.Member,
    *,
    reason="No reason provided"
):

    if member == ctx.author:
        await ctx.send("You cannot warn yourself.")
        return

    if member.bot:
        await ctx.send("You cannot warn a bot.")
        return

    if member.top_role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
        await ctx.send("You cannot warn this member.")
        return

    await ctx.send(
        f"⚠️ {member.mention} has received a warning.\n"
        f"Reason: {reason}",
        allowed_mentions=discord.AllowedMentions.none()
    )


# ==========================================
# CLEAR COMMAND - STAFF ONLY
# ==========================================

@bot.command(name="clear")
@commands.has_permissions(manage_messages=True)
async def clear_command(ctx, amount: int):

    if amount < 1 or amount > 100:

        await ctx.send(
            "Choose an amount between 1 and 100."
        )
        return

    deleted = await ctx.channel.purge(
        limit=amount + 1
    )

    await ctx.send(
        f"Deleted {max(0, len(deleted) - 1)} messages.",
        delete_after=5
    )


# ==========================================
# KICK COMMAND - STAFF ONLY
# ==========================================

@bot.command(name="kick")
@commands.has_permissions(kick_members=True)
async def kick_command(
    ctx,
    member: discord.Member,
    *,
    reason="No reason provided"
):

    if member == ctx.author or member == ctx.guild.owner:
        await ctx.send("You cannot kick this member.")
        return

    if member.top_role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
        await ctx.send("You cannot kick this member.")
        return

    try:

        await member.kick(reason=f"{ctx.author}: {reason}")

        await ctx.send(
            f"👢 {member} has been kicked. Reason: {reason}"
        )

    except discord.Forbidden:

        await ctx.send(
            "I don't have permission to kick this member."
        )


# ==========================================
# BAN COMMAND - STAFF ONLY
# ==========================================

@bot.command(name="ban")
@commands.has_permissions(ban_members=True)
async def ban_command(
    ctx,
    member: discord.Member,
    *,
    reason="No reason provided"
):

    if member == ctx.author or member == ctx.guild.owner:
        await ctx.send("You cannot ban this member.")
        return

    if member.top_role >= ctx.author.top_role and ctx.author != ctx.guild.owner:
        await ctx.send("You cannot ban this member.")
        return

    try:

        await member.ban(
            reason=f"{ctx.author}: {reason}"
        )

        await ctx.send(
            f"🔨 {member} has been banned. Reason: {reason}"
        )

    except discord.Forbidden:

        await ctx.send(
            "I don't have permission to ban this member."
        )


# ==========================================
# PLAYER FINDER COMMAND
# ==========================================

@bot.command(name="find")
@commands.guild_only()
async def find_command(ctx):

    existing = get_active_request(ctx.author.id)

    if existing:

        await ctx.send(
            "You already have an active player request!"
        )
        return

    finder_channel = bot.get_channel(
        FINDER_CHANNEL_ID
    )

    if finder_channel is None:

        try:

            finder_channel = await bot.fetch_channel(
                FINDER_CHANNEL_ID
            )

        except (
            discord.NotFound,
            discord.Forbidden,
            discord.HTTPException
        ):

            await ctx.send(
                "I cannot access the gaming-chat channel. "
                "Check the channel ID and bot permissions."
            )
            return

    if not isinstance(finder_channel, discord.TextChannel):

        await ctx.send(
            "The configured finder channel is not a text channel."
        )
        return

    if finder_channel.guild.id != ctx.guild.id:

        await ctx.send(
            "The gaming-chat channel must belong to this server."
        )
        return

    game_list = "\n".join(
        f"🎮 {game.title()}"
        for game in GAME_ROLES
    )

    await ctx.send(
        "**🎮 PLAYER FINDER**\n\n"
        "Which game are you looking to play?\n\n"
        f"{game_list}\n\n"
        "Type the game name."
    )

    def check(message):

        return (
            message.author.id == ctx.author.id
            and message.channel.id == ctx.channel.id
            and not message.author.bot
        )

    try:

        # GAME SELECTION

        game_message = await bot.wait_for(
            "message",
            timeout=120,
            check=check
        )

        game_input = game_message.content.lower().strip()

        game = next(
            (
                name
                for name in GAME_ROLES
                if name == game_input
            ),
            None
        )

        if game is None:

            await ctx.send(
                "Invalid game. Please use one of the listed names."
            )
            return

        # NUMBER OF PLAYERS

        await ctx.send(
            "How many additional players are you looking for? "
            "Enter a number between 1 and 20."
        )

        players_message = await bot.wait_for(
            "message",
            timeout=120,
            check=check
        )

        try:

            players = int(
                players_message.content.strip()
            )

            if not 1 <= players <= 20:
                raise ValueError

        except ValueError:

            await ctx.send(
                "Please enter a number between 1 and 20."
            )
            return

        # DESCRIPTION

        await ctx.send(
            "Write a description for your request.\n"
            "Type `skip` if you don't want to add one."
        )

        description_message = await bot.wait_for(
            "message",
            timeout=120,
            check=check
        )

        description = description_message.content.strip()

        if description.lower() == "skip":
            description = "No additional details."

        if len(description) > 500:

            await ctx.send(
                "Your description cannot exceed 500 characters."
            )
            return

        # CHECK AGAIN

        existing = get_active_request(ctx.author.id)

        if existing:

            await ctx.send(
                "You already have an active player request!"
            )
            return

        # CREATE EMBED

        embed = create_request_embed(
            author_id=ctx.author.id,
            game=game,
            players=players,
            description=description
        )

        view = PlayerFinderView()

        # PUBLISH REQUEST

        sent_message = await finder_channel.send(
            embed=embed,
            view=view,
            allowed_mentions=discord.AllowedMentions.none()
        )

        # SAVE REQUEST TO SQLITE

        try:

            save_request(
                message_id=sent_message.id,
                guild_id=ctx.guild.id,
                channel_id=finder_channel.id,
                author_id=ctx.author.id,
                game=game,
                players=players,
                description=description
            )

        except sqlite3.Error:

            await sent_message.delete()

            await ctx.send(
                "The request could not be saved. Please try again."
            )
            raise

        await ctx.send(
            f"✅ Your player request has been posted in "
            f"{finder_channel.mention}!"
        )

    except asyncio.TimeoutError:

        await ctx.send(
            "⏰ Player Finder timed out. "
            "Please try again with `!find`."
        )



# ==========================================
# ECONOMY COMMANDS
# ==========================================

@bot.command(name="balance")
@commands.guild_only()
async def balance_command(ctx, member: discord.Member = None):
    member = member or ctx.author
    user = ensure_economy_user(ctx.guild.id, member.id)
    embed = discord.Embed(
        title=f"💰 {member.display_name}'s Balance",
        description=f"**{user['coins']:,} Yukos**",
        color=discord.Color.gold()
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    await ctx.send(embed=embed)


@bot.command(name="dailyyukos")
@commands.guild_only()
async def dailyyukos_command(ctx):
    user = ensure_economy_user(ctx.guild.id, ctx.author.id)
    now = time.time()
    remaining = 24 * 60 * 60 - (now - user["last_daily"])
    if remaining > 0:
        hours = int(remaining // 3600)
        minutes = int((remaining % 3600) // 60)
        await ctx.send(f"⏳ You can claim your daily reward again in **{hours}h {minutes}m**.")
        return

    reward = random.randint(DAILY_MIN_COINS, DAILY_MAX_COINS)
    streak = user["daily_streak"] + 1 if user["last_daily"] and now - user["last_daily"] <= 48 * 3600 else 1

    connection = get_database()
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            UPDATE economy_users
            SET coins = coins + ?, last_daily = ?, daily_streak = ?
            WHERE guild_id = ? AND user_id = ?
        """, (reward, now, streak, ctx.guild.id, ctx.author.id))
        add_transaction(ctx.guild.id, ctx.author.id, reward, "daily",
                        "Daily Yukos reward", connection=connection)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    unlocked = check_economy_achievements(ctx.guild.id, ctx.author.id)
    updated = ensure_economy_user(ctx.guild.id, ctx.author.id)
    result = f"🎁 You received **{reward} Yukos**! Your balance is now **{updated['coins']:,} Yukos**."
    if "loyal_member" in unlocked:
        result += "\n🏆 Achievement unlocked: **Loyal Member**!"
    if "rich_player" in unlocked:
        result += "\n🏆 Achievement unlocked: **Rich Player**!"
    await ctx.send(result)


@bot.command(name="transfer")
@commands.guild_only()
@commands.has_permissions(administrator=True)
async def transfer_command(ctx, member: discord.Member, amount: int, *, reason="Admin coin grant"):
    if member.bot or member.id == ctx.author.id:
        await ctx.send("❌ Choose another server member, not yourself or a bot.")
        return
    if not 1 <= amount <= 1000000:
        await ctx.send("❌ Enter an amount between 1 and 1,000,000.")
        return

    ensure_economy_user(ctx.guild.id, member.id)
    connection = get_database()
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            UPDATE economy_users SET coins = coins + ?
            WHERE guild_id = ? AND user_id = ?
        """, (amount, ctx.guild.id, member.id))
        add_transaction(
            ctx.guild.id, member.id, amount, "admin_grant",
            f"Granted by {ctx.author}: {reason}",
            related_user_id=ctx.author.id, connection=connection
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    check_economy_achievements(ctx.guild.id, member.id)
    await ctx.send(
        f"💰 {member.mention} received **{amount:,} Yukos** from an administrator.\n"
        f"Reason: {reason}",
        allowed_mentions=discord.AllowedMentions(users=False)
    )


@bot.command(name="shop")
@commands.guild_only()
async def shop_command(ctx, *, category: str = None):
    categories = sorted({item["category"] for item in SHOP_ITEMS.values()})
    if category is None:
        embed = discord.Embed(title="🛒 Community Shop", description="Choose a category with `!shop <category>`.\n" + "\n".join(f"• {name}" for name in categories), color=discord.Color.blurple())
        embed.set_footer(text="Use !shop Anime Plushies, !shop People, !shop Titles, etc.")
        await ctx.send(embed=embed)
        return

    normalized = category.casefold()
    matches = [(item_id, item) for item_id, item in SHOP_ITEMS.items()
               if item["category"].casefold() == normalized or item["category"].split(" / ")[0].casefold() == normalized]
    if not matches:
        await ctx.send("❌ Category not found. Use `!shop` to see categories.")
        return

    embed = discord.Embed(title=f"🛒 {category}", color=discord.Color.blurple())
    for item_id, item in matches:
        price = f"{item['price']:,} Yukos" if item["price"] is not None else "Price/rarity pending"
        rarity = item["rarity"] or "Pending"
        embed.add_field(name=f"{item_id} — {item['name']}", value=f"**{rarity}** · {price}", inline=False)
    embed.set_footer(text="Use !buy <item_id> to purchase. Anime characters are grouped under their anime.")
    await ctx.send(embed=embed)


@bot.command(name="buy")
@commands.guild_only()
async def buy_command(ctx, item_id: str):
    item = SHOP_ITEMS.get(item_id.upper())
    if not item:
        await ctx.send("❌ Item not found. Use `!shop` to browse the store.")
        return
    if item["price"] is None:
        await ctx.send("⏳ This item is not available yet because its price or rarity has not been finalized.")
        return

    ensure_economy_user(ctx.guild.id, ctx.author.id)
    connection = get_database()
    try:
        connection.execute("BEGIN IMMEDIATE")
        owned = connection.execute("SELECT 1 FROM user_collection WHERE guild_id=? AND user_id=? AND item_id=?",
                                   (ctx.guild.id, ctx.author.id, item_id.upper())).fetchone()
        if owned:
            connection.rollback()
            await ctx.send("❌ You already own this item.")
            return
        user = connection.execute("SELECT coins FROM economy_users WHERE guild_id=? AND user_id=?",
                                  (ctx.guild.id, ctx.author.id)).fetchone()
        if not user or user["coins"] < item["price"]:
            connection.rollback()
            await ctx.send("❌ You do not have enough Yukos.")
            return
        connection.execute("UPDATE economy_users SET coins=coins-?, total_spent=total_spent+?, total_purchases=total_purchases+1 WHERE guild_id=? AND user_id=?",
                           (item["price"], item["price"], ctx.guild.id, ctx.author.id))
        connection.execute("INSERT INTO user_collection (guild_id,user_id,item_id,purchased_at) VALUES (?,?,?,?)",
                           (ctx.guild.id, ctx.author.id, item_id.upper(), time.time()))
        if item["type"] == "title":
            connection.execute("UPDATE economy_users SET profile_title=? WHERE guild_id=? AND user_id=?",
                               (item["title"], ctx.guild.id, ctx.author.id))
        add_transaction(ctx.guild.id, ctx.author.id, -item["price"], "purchase", f"Purchased {item['name']}", connection=connection)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    first_purchase = unlock_achievement(ctx.guild.id, ctx.author.id, "first_purchase")
    unlocked = check_economy_achievements(ctx.guild.id, ctx.author.id)
    response = f"✅ You purchased **{item['name']}** ({item['rarity']}) for **{item['price']:,} Yukos**!"
    if item["type"] == "title":
        response += f"\nYour profile title is now **{item['title']}**."
    if first_purchase:
        response += "\n🏆 Achievement unlocked: **First Purchase**!"
    for key, name in (("collector", "Collector"), ("big_spender", "Big Spender")):
        if key in unlocked:
            response += f"\n🏆 Achievement unlocked: **{name}**!"
    await ctx.send(response)


@bot.command(name="collection")
@commands.guild_only()
async def collection_command(ctx, member: discord.Member = None):
    member = member or ctx.author
    ensure_economy_user(ctx.guild.id, member.id)
    connection = get_database()
    try:
        rows = connection.execute("SELECT item_id FROM user_collection WHERE guild_id=? AND user_id=? ORDER BY purchased_at",
                                  (ctx.guild.id, member.id)).fetchall()
    finally:
        connection.close()
    if not rows:
        await ctx.send(f"📦 **{member.display_name}** has no collectibles yet. Use `!shop` to browse.")
        return
    lines = []
    for row in rows:
        item = SHOP_ITEMS.get(row["item_id"])
        if item:
            lines.append(f"• **{item['name']}** — {item['category']} ({item['rarity'] or 'Pending'})")
    embed = discord.Embed(title=f"📦 {member.display_name}'s Collection", description="\n".join(lines), color=discord.Color.blurple())
    embed.set_footer(text=f"{len(lines)} collectible(s) owned")
    await ctx.send(embed=embed)


@bot.command(name="transactions")
@commands.guild_only()
async def transactions_command(ctx, member: discord.Member = None):
    member = member or ctx.author
    ensure_economy_user(ctx.guild.id, member.id)
    connection = get_database()
    try:
        rows = connection.execute("""
            SELECT amount, description, created_at
            FROM economy_transactions
            WHERE guild_id = ? AND user_id = ?
            ORDER BY created_at DESC LIMIT 10
        """, (ctx.guild.id, member.id)).fetchall()
    finally:
        connection.close()

    embed = discord.Embed(
        title=f"📜 {member.display_name}'s Recent Transactions",
        color=discord.Color.blurple()
    )
    if not rows:
        embed.description = "No transactions recorded yet."
    else:
        lines = []
        for row in rows:
            amount = row["amount"]
            sign = "+" if amount > 0 else ""
            stamp = datetime.fromtimestamp(row["created_at"], tz=timezone.utc)
            relative = discord.utils.format_dt(stamp, style="R")
            lines.append(f"**{sign}{amount:,} Yukos** — {row['description']} ({relative})")
        embed.description = "\n".join(lines)
    await ctx.send(embed=embed)


# ==========================================
# XP, LEVELS AND ACHIEVEMENTS
# ==========================================

@bot.command(name="rank")
@commands.guild_only()
async def rank_command(ctx, member: discord.Member = None):
    member = member or ctx.author
    user = ensure_economy_user(ctx.guild.id, member.id)
    level = get_level(user["xp"])
    next_level_xp = 100 * (level + 1) ** 2
    embed = discord.Embed(
        title=f"⭐ {member.display_name}'s Rank",
        color=discord.Color.blurple()
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.add_field(name="Level", value=str(level), inline=True)
    embed.add_field(name="Total XP", value=f"{user['xp']:,}", inline=True)
    embed.add_field(name="XP to next level", value=f"{next_level_xp - user['xp']:,}", inline=True)
    embed.add_field(name="Profile Title", value=user["profile_title"] or "None", inline=False)
    await ctx.send(embed=embed)


@bot.command(name="leaderboard")
@commands.guild_only()
async def leaderboard_command(ctx):
    connection = get_database()
    try:
        rows = connection.execute("""
            SELECT user_id, xp FROM economy_users
            WHERE guild_id = ? ORDER BY xp DESC, user_id ASC LIMIT 10
        """, (ctx.guild.id,)).fetchall()
    finally:
        connection.close()

    embed = discord.Embed(title="🏆 XP Leaderboard", color=discord.Color.gold())
    if not rows:
        embed.description = "No XP rankings yet. Chat to start earning XP!"
    else:
        lines = []
        for position, row in enumerate(rows, start=1):
            member = ctx.guild.get_member(row["user_id"])
            name = member.display_name if member else f"User {row['user_id']}"
            lines.append(f"**{position}.** {name} — Level {get_level(row['xp'])} ({row['xp']:,} XP)")
        embed.description = "\n".join(lines)
    await ctx.send(embed=embed)


@bot.command(name="achievements")
@commands.guild_only()
async def achievements_command(ctx, member: discord.Member = None):
    member = member or ctx.author
    ensure_economy_user(ctx.guild.id, member.id)
    check_economy_achievements(ctx.guild.id, member.id)

    names = {
        "first_purchase": ("First Purchase", "Make your first shop purchase."),
        "collector": ("Collector", "Buy 5 shop items."),
        "rich_player": ("Rich Player", "Reach a balance of 1,000 Yukos."),
        "big_spender": ("Big Spender", "Spend 5,000 Yukos in the shop."),
        "loyal_member": ("Loyal Member", "Claim daily Yukos 7 days in a row."),
        "level_10": ("Level Up", "Reach level 10."),
        "veteran": ("Veteran", "Reach level 25."),
    }
    connection = get_database()
    try:
        rows = connection.execute("""
            SELECT achievement_key FROM user_achievements
            WHERE guild_id = ? AND user_id = ?
        """, (ctx.guild.id, member.id)).fetchall()
    finally:
        connection.close()

    unlocked = {row["achievement_key"] for row in rows}
    lines = []
    for key, (name, description) in names.items():
        marker = "🏆" if key in unlocked else "🔒"
        lines.append(f"{marker} **{name}** — {description}")
    embed = discord.Embed(
        title=f"🎖️ {member.display_name}'s Achievements",
        description="\n".join(lines),
        color=discord.Color.gold()
    )
    await ctx.send(embed=embed)


@bot.listen("on_message")
async def award_message_xp(message):
    if message.guild is None or message.author.bot or message.content.startswith("!"):
        return

    ensure_economy_user(message.guild.id, message.author.id)
    now = time.time()
    connection = get_database()
    try:
        row = connection.execute("""
            SELECT last_xp_at FROM economy_users
            WHERE guild_id = ? AND user_id = ?
        """, (message.guild.id, message.author.id)).fetchone()

        if row and now - row["last_xp_at"] >= XP_MESSAGE_COOLDOWN:
            amount = random.randint(XP_MIN_PER_MESSAGE, XP_MAX_PER_MESSAGE)
            connection.execute("""
                UPDATE economy_users SET xp = xp + ?, last_xp_at = ?
                WHERE guild_id = ? AND user_id = ?
            """, (amount, now, message.guild.id, message.author.id))
            connection.commit()
    finally:
        connection.close()

    check_economy_achievements(message.guild.id, message.author.id)


# ==========================================
# COMMAND ERROR HANDLER
# ==========================================

@bot.event
async def on_command_error(ctx, error):

    if isinstance(error, commands.MissingPermissions):

        await ctx.send(
            "❌ You don't have permission to use this command."
        )

    elif isinstance(error, commands.MissingRequiredArgument):

        await ctx.send(
            "❌ Missing command argument. Check `!help`."
        )

    elif isinstance(error, commands.MemberNotFound):

        await ctx.send(
            "❌ Member not found."
        )

    elif isinstance(error, commands.BadArgument):

        await ctx.send(
            "❌ Invalid argument. Please check your command."
        )

    elif isinstance(error, commands.CommandNotFound):

        return

    else:

        print(f"Command error: {error}")

        await ctx.send(
            "❌ Something went wrong while executing this command."
        )


# ==========================================
# START BOT
# ==========================================

bot.run(TOKEN)
