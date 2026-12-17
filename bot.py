import discord
import os

TOKEN = os.getenv("MTU4Mjg4NzcxNTk5OTg0NjYxMg.Gupq8V.9MX4u-IvXz7criXksweecXoS_OFy0JC5HT7H-Q")

CHANNEL_IDS = {
    1577598629999415347,
}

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

intents = discord.Intents.default()
intents.message_content = True

bot = discord.Client(intents=intents)

@bot.event
async def on_ready():
    print(f"Bot online: {bot.user}")


@bot.event
async def on_message(message):

    if message.author == bot.user or message.webhook_id:
        return

    print("Mensagem recebida:", message.content)

    if message.guild is None:
        return

    if message.channel.id not in CHANNEL_IDS:
        return

    content = message.content.lower()

    for embed in message.embeds:
        content += " " + (embed.title or "").lower()
        content += " " + (embed.description or "").lower()

        for field in embed.fields:
            content += " " + field.name.lower()
            content += " " + field.value.lower()

    found_roles = set()

    for game, role_id in GAME_ROLES.items():
        if game in content:
            found_roles.add(role_id)

    for role_id in found_roles:
        role = message.guild.get_role(role_id)

        if role:
            await message.reply(
                role.mention,
                allowed_mentions=discord.AllowedMentions(
                    roles=True,
                    everyone=False
                )
            )

import os

bot.run("MTU4Mjg4NzcxNTk5OTg0NjYxMg.Gupq8V.9MX4u-IvXz7criXksweecXoS_OFy0JC5HT7H-Q")
