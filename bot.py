import os
import sqlite3
import time
import asyncio

import discord
from discord.ext import commands, tasks


# ==========================================
# CONFIGURATION
# ==========================================

TOKEN = os.getenv("DISCORD_TOKEN")

if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN is not configured")

# Channel where keyword pings are detected
CHANNEL_IDS = {
    1577598629999415347,
}

# Player Finder destination channel
FINDER_CHANNEL_ID = 1577737923971911762

# SQLite database
DATABASE_PATH = os.getenv("DATABASE_PATH", "gaming_bot.db")

# Player request duration: 30 minutes
REQUEST_DURATION = 30 * 60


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

    if not message.author.bot and message.guild is not None:

        if message.channel.id in CHANNEL_IDS:

            content = message.content.lower()

            for embed in message.embeds:

                content += " " + (embed.title or "").lower()
                content += " " + (embed.description or "").lower()

                for field in embed.fields:
                    content += " " + field.name.lower()
                    content += " " + field.value.lower()

            for game, keywords in GAME_KEYWORDS.items():

                if any(keyword in content for keyword in keywords):

                    role = message.guild.get_role(
                        GAME_ROLES[game]
                    )

                    if role:

                        await message.channel.send(
                            role.mention,
                            allowed_mentions=discord.AllowedMentions(
                                roles=True,
                                everyone=False
                            )
                        )

    # Keep prefix commands working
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
            "`!quiz` - Gaming quiz (coming soon)\n"
            "`!tournament` - Tournament management (coming soon)"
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
            "`!balance` - Check coins (coming soon)\n"
            "`!dailycoins` - Daily coins (coming soon)\n"
            "`!transfer` - Transfer coins (coming soon)\n"
            "`!shop` - View the shop (coming soon)\n"
            "`!rank` - View XP and level (coming soon)\n"
            "`!leaderboard` - View rankings (coming soon)\n"
            "`!achievements` - View achievements (coming soon)\n"
            "`!daily` - View daily challenge (coming soon)"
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
