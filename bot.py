import discord
from discord.ext import commands
import aiohttp
import os
from bs4 import BeautifulSoup

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents)

LAEREPLADS_URL = "https://pms.laerepladsen.dk/api/soeg-opslag-kort/Data-%20og%20kommunikationsuddannelsen/-1"
LAEREPLADS_PARAMS = {
    "aftaleFilter": "alle",
    "medarbejdereFilter": "alle",
    "zoom": "0",
    "north": "58.0",
    "south": "54.4",
    "east": "15.3",
    "west": "7.9"
}
LAEREPLADS_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/147.0.0.0 Safari/537.36",
    "Referer": "https://pms.laerepladsen.dk/soeg-opslag/0/Data-%20og%20kommunikationsuddannelsen/-1"
}

JOBINDEX_URL = "https://www.jobindex.dk/jobsoegning"
JOBINDEX_PARAMS = {
    "q": "lærling IT data kommunikation",
    "jobage": "14"
}
JOBINDEX_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/147.0.0.0 Safari/537.36",
    "Accept-Language": "da-DK,da;q=0.9"
}

@bot.event
async def on_ready():
    print(f'Logget ind som {bot.user}')
    try:
        synced = await bot.tree.sync()
        print(f"Synkroniserede {len(synced)} kommando(er).")
    except Exception as e:
        print(f"Sync fejl: {e}")

@bot.tree.command(name="ping", description="Tester om botten er i live")
async def ping(interaction: discord.Interaction):
    await interaction.response.send_message("Pong! 🚀")

async def hent_laereplads_opslag(session):
    try:
        async with session.get(LAEREPLADS_URL, params=LAEREPLADS_PARAMS, headers=LAEREPLADS_HEADERS, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                print(f"Laerepladsen HTTP {resp.status}")
                return []
            data = await resp.json(content_type=None)

        alle_opslag = []
        for laerested in data.get('laeresteder', []):
            for opslag in laerested.get('opslag', []):
                uddannelse = opslag.get('uddannelse', {})
                if opslag.get('status') == 'SYNLIG' and uddannelse.get('cosaFormal') == '1205':
                    opslag['_virksomhedNavn'] = laerested.get('navn', 'Ukendt firma')
                    opslag['_by'] = laerested.get('kommune', '') or laerested.get('postnummer', '')
                    alle_opslag.append(opslag)

        print(f"Laerepladsen: {len(alle_opslag)} IT-opslag fundet")
        alle_opslag.sort(key=lambda x: x.get('publiceringsdato', ''), reverse=True)
        return alle_opslag

    except Exception as e:
        print(f"Laerepladsen fejl: {e}")
        return []

async def hent_jobindex_opslag(session):
    try:
        async with session.get(JOBINDEX_URL, params=JOBINDEX_PARAMS, headers=JOBINDEX_HEADERS, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                print(f"Jobindex HTTP {resp.status}")
                return []
            html = await resp.text()

        soup = BeautifulSoup(html, 'html.parser')
        opslag = []

        for job in soup.select('.PaidJob, .jix_robotjob')[:5]:
            titel_el = job.select_one('h4 a, .jix-toolbar-top a')
            firma_el = job.select_one('.jix_robotjob-company, h4 + div')
            
            if not titel_el:
                continue

            titel = titel_el.get_text(strip=True)
            firma = firma_el.get_text(strip=True) if firma_el else 'Ukendt firma'
            link = titel_el.get('href', '')
            if link and not link.startswith('http'):
                link = 'https://www.jobindex.dk' + link

            opslag.append({
                'titel': titel,
                'firma': firma,
                'link': link
            })

        print(f"Jobindex: {len(opslag)} opslag fundet")
        return opslag

    except Exception as e:
        print(f"Jobindex fejl: {e}")
        return []

@bot.tree.command(name="jobs", description="Viser de seneste IT-lærepladser fra Laerepladsen.dk og Jobindex")
async def fetch_jobs(interaction: discord.Interaction):
    await interaction.response.defer()

    async with aiohttp.ClientSession() as session:
        laereplads_opslag, jobindex_opslag = await asyncio.gather(
            hent_laereplads_opslag(session),
            hent_jobindex_opslag(session)
        )

    svar = ""

    # Laerepladsen sektion
    svar += "## 🎓 Lærepladsen.dk\n"
    if laereplads_opslag:
        for opslag in laereplads_opslag[:3]:
            titel = opslag.get('titel', 'Læreplads søges')
            firma = opslag['_virksomhedNavn']
            by = opslag['_by']
            dato = opslag.get('publiceringsdato', '?')
            frist = opslag.get('ansoegningsfrist', 'Ikke angivet')
            speciale = opslag.get('speciale', {}).get('navn', '')
            opslag_id = opslag.get('id')
            link = f"https://pms.laerepladsen.dk/vis-opslag/{opslag_id}" if opslag_id else "https://pms.laerepladsen.dk/soeg-opslag"

            svar += f"📌 **{titel}**\n"
            svar += f"🏢 {firma} • 📍 {by}\n"
            if speciale:
                svar += f"🎓 {speciale}\n"
            svar += f"📅 {dato} • ⏳ Frist: {frist}\n"
            svar += f"🔗 [Se opslag]({link})\n"
            svar += "─────────────────\n"
    else:
        svar += "😕 Ingen aktive Data/IT-opslag fundet lige nu.\n"

    # Jobindex sektion
    svar += "\n## 💼 Jobindex\n"
    if jobindex_opslag:
        for job in jobindex_opslag[:3]:
            svar += f"📌 **{job['titel']}**\n"
            svar += f"🏢 {job['firma']}\n"
            svar += f"🔗 [Se opslag]({job['link']})\n"
            svar += "─────────────────\n"
    else:
        svar += "😕 Ingen opslag fundet på Jobindex.\n"

    # Discord har 2000 tegn grænse
    if len(svar) > 1990:
        svar = svar[:1990] + "\n..."

    await interaction.followup.send(svar)


import asyncio
# Start botten (SÆT DIN KOPIEREDE TOKEN IND HER)
# Husk at beholde anførselstegnene omkring tokenen
bot.run('')