import os
import discord

TOKEN = os.getenv("DISCORD_TOKEN")

if not TOKEN:
    raise RuntimeError("DISCORD_TOKEN não está configurado")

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

GAME_KEYWORDS = {
    "brawl stars": ["brawl stars", "brawl"],
    "fortnite": ["fortnite", "v-bucks", "battle royale"],
    "counter-strike": ["counter-strike 2", "cs2", "faceit", "premier"],
    "roblox": ["roblox", "robux"],
    "rocket league": ["rocket league"],
    "valorant": ["valorant", "operation nightfall"],
    "minecraft": ["minecraft", "java", "bedrock", "marketplace"],
    "among us": ["among us", "crewmates"],
    "chess.com": ["chess.com", "brilliant", "blitz", "rapid", "bullet"]
}

intents = discord.Intents.default()
intents.message_content = True

bot = discord.Client(intents=intents)

history_checked = False


async def process_message(message):
    if message.author == bot.user:
        return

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

    for game, keywords in GAME_KEYWORDS.items():
        if any(keyword in content for keyword in keywords):
            role_id = GAME_ROLES[game]
            role = message.guild.get_role(role_id)

            if role:
                await message.channel.send(
                    role.mention,
                    allowed_mentions=discord.AllowedMentions(
                        roles=True,
                        everyone=False
                    )
                )


@bot.event
async def on_ready():
    global history_checked

    print(f"Bot online: {bot.user}")

    if history_checked:
        return

    history_checked = True

    for channel_id in CHANNEL_IDS:
        channel = await bot.fetch_channel(channel_id)

        if channel is None:
            print("Canal não encontrado:", channel_id)
            continue

        print("A analisar mensagens antigas...")

        async for message in channel.history(limit=100, oldest_first=True):
            await process_message(message)

    print("Análise das mensagens antigas concluída!")


@bot.event
async def on_ready():
    global history_checked

    print(f"Bot online: {bot.user}")

    if history_checked:
        return

    history_checked = True

    for channel_id in CHANNEL_IDS:

        channel = bot.get_channel(channel_id)

        if channel is None:
            try:
                channel = await bot.fetch_channel(channel_id)
            except discord.Forbidden:
                print(f"Sem acesso ao canal: {channel_id}")
                continue
            except discord.NotFound:
                print(f"Canal não encontrado: {channel_id}")
                continue

        print("A analisar mensagens antigas...")

        try:
            async for message in channel.history(limit=100, oldest_first=True):
                await process_message(message)

        except discord.Forbidden:
            print(f"Sem permissão para ler histórico: {channel_id}")
            continue

    print("Análise das mensagens antigas concluída!")
