import os
import asyncio
from aiohttp import web
import re
import sqlite3
from datetime import datetime, timezone
import discord
from discord.ext import commands

OWNER_ID = int(os.getenv("OWNER_ID", "0"))
TOKEN = os.getenv("DISCORD_TOKEN", "")
DB_PATH = os.getenv("DATABASE_PATH", "david02255.db")
PREFIX = "."

intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.message_content = True
bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)

def utcnow():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def db():
    return sqlite3.connect(DB_PATH)

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS command_audit(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            executor_id TEXT, command TEXT, target_id TEXT,
            guild_id TEXT, guild_name TEXT, occurred_at TEXT, outcome TEXT
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS observed_names(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT, username TEXT, global_name TEXT, guild_nick TEXT,
            observed_at TEXT, guild_id TEXT
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS report_records(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            target_id TEXT NOT NULL, reason TEXT NOT NULL,
            reporter_id TEXT NOT NULL, guild_id TEXT, guild_name TEXT,
            created_at TEXT NOT NULL
        )""")

async def audit(ctx, command, target_id="", outcome="ok"):
    with db() as con:
        con.execute("""INSERT INTO command_audit
        (executor_id,command,target_id,guild_id,guild_name,occurred_at,outcome)
        VALUES(?,?,?,?,?,?,?)""",
        (str(ctx.author.id), command, str(target_id),
         str(ctx.guild.id) if ctx.guild else None,
         ctx.guild.name if ctx.guild else "DM", utcnow(), outcome))

def record_user(user, guild_id=None, nick=None):
    with db() as con:
        con.execute("""INSERT INTO observed_names
        (user_id,username,global_name,guild_nick,observed_at,guild_id)
        VALUES(?,?,?,?,?,?)""",
        (str(user.id), user.name, getattr(user,"global_name",None), nick,
         utcnow(), str(guild_id) if guild_id else None))

@bot.event
async def on_ready():
    init_db()
    print(f"Ready as {bot.user} ({bot.user.id})")

@bot.event
async def on_member_join(member):
    record_user(member, member.guild.id, member.nick)

@bot.event
async def on_member_update(before, after):
    if before.nick != after.nick:
        record_user(after, after.guild.id, after.nick)

@bot.event
async def on_user_update(before, after):
    if before.name != after.name or before.global_name != after.global_name:
        record_user(after)

def snowflake_created_at(user_id: int):
    # Discord snowflake epoch
    ms = (user_id >> 22) + 1420070400000
    return datetime.fromtimestamp(ms/1000, timezone.utc)

@bot.command(name="profile")
async def profile(ctx, user_id: str):
    if ctx.author.id != OWNER_ID or OWNER_ID == 0:
        await audit(ctx, "profile", user_id, "unauthorized")
        return
    if not re.fullmatch(r"\d{17,20}", user_id):
        await ctx.reply("Provide a valid Discord user ID (17–20 digits).", mention_author=False)
        await audit(ctx, "profile", user_id, "invalid_id")
        return
    await audit(ctx, "profile", user_id)
    uid=int(user_id)
    user=None
    try:
        user=await bot.fetch_user(uid)
    except (discord.NotFound, discord.HTTPException):
        pass
    created=snowflake_created_at(uid)
    guild_nick="Unavailable outside a shared guild"
    if ctx.guild:
        member=ctx.guild.get_member(uid)
        if member:
            guild_nick=member.nick or "No server nickname"
            record_user(member, ctx.guild.id, member.nick)
    if user:
        username=f"{user.name}"
        display=getattr(user,"global_name",None) or user.name
        avatar=user.display_avatar.url
    else:
        username="Not retrievable by bot"
        display="Not retrievable by bot"
        avatar=None
    embed=discord.Embed(title="User Profile Report", color=discord.Color.blurple(),
                        timestamp=datetime.now(timezone.utc))
    embed.add_field(name="Discord ID", value=str(uid), inline=False)
    embed.add_field(name="Username", value=username, inline=True)
    embed.add_field(name="Display name", value=display, inline=True)
    embed.add_field(name="Account created (UTC)", value=created.strftime("%Y-%m-%d %H:%M:%S UTC"), inline=False)
    embed.add_field(name="Account age", value=f"{(datetime.now(timezone.utc)-created).days} days", inline=True)
    embed.add_field(name="Server nickname", value=guild_nick, inline=True)
    embed.add_field(name="Command run at (UTC)", value=utcnow(), inline=False)
    embed.add_field(name="Server", value=f"{ctx.guild.name}\nID: {ctx.guild.id}" if ctx.guild else "DM\nNo server ID", inline=False)
    embed.add_field(name="Command executor ID", value=str(ctx.author.id), inline=False)
    embed.set_footer(text="Historical names are only available if this bot observed and recorded them.")
    if avatar: embed.set_thumbnail(url=avatar)
    await ctx.reply(embed=embed, mention_author=False)


@bot.command(name="report")
async def create_report(ctx, user_id: str, *, reason: str):
    """Create a single evidence report record; does not submit to Discord Trust & Safety."""
    if ctx.author.id != OWNER_ID or OWNER_ID == 0:
        await audit(ctx, "report", user_id, "unauthorized")
        return
    if not re.fullmatch(r"\d{17,20}", user_id):
        await ctx.reply("Provide a valid Discord user ID (17–20 digits).", mention_author=False)
        await audit(ctx, "report", user_id, "invalid_id")
        return
    reason = reason.strip()
    if not reason or len(reason) > 900:
        await ctx.reply("Reason must be between 1 and 900 characters.", mention_author=False)
        await audit(ctx, "report", user_id, "invalid_reason")
        return
    created = utcnow()
    with db() as con:
        cur = con.execute("""INSERT INTO report_records
            (target_id,reason,reporter_id,guild_id,guild_name,created_at)
            VALUES(?,?,?,?,?,?)""",
            (user_id, reason, str(ctx.author.id),
             str(ctx.guild.id) if ctx.guild else None,
             ctx.guild.name if ctx.guild else "DM", created))
        report_id = cur.lastrowid
    await audit(ctx, "report", user_id, f"record_created:{report_id}")
    embed = discord.Embed(title="Evidence Report Record Created",
        description="This is a local evidence record only; it has **not** been submitted to Discord Trust & Safety.",
        color=discord.Color.orange(), timestamp=datetime.now(timezone.utc))
    embed.add_field(name="Report Reference", value=f"`R-{report_id:06d}`", inline=True)
    embed.add_field(name="Target User ID", value=f"`{user_id}`", inline=True)
    embed.add_field(name="Reason", value=reason, inline=False)
    embed.add_field(name="Reported by (owner)", value=f"`{ctx.author.id}`", inline=True)
    embed.add_field(name="Server", value=f"{ctx.guild.name}\nID: {ctx.guild.id}" if ctx.guild else "DM", inline=True)
    embed.add_field(name="Recorded at (UTC)", value=created, inline=False)
    embed.set_footer(text="Review evidence and submit through Discord's official reporting flow if appropriate.")
    await ctx.reply(embed=embed, mention_author=False)

@bot.command(name="reportview")
async def report_view(ctx, report_ref: str):
    if ctx.author.id != OWNER_ID or OWNER_ID == 0:
        return
    raw = report_ref.upper().removeprefix("R-")
    if not raw.isdigit():
        await ctx.reply("Use a report reference such as `R-000001`.", mention_author=False)
        return
    with db() as con:
        row = con.execute("SELECT target_id,reason,reporter_id,guild_id,guild_name,created_at FROM report_records WHERE id=?", (int(raw),)).fetchone()
    if not row:
        await ctx.reply("Report record not found.", mention_author=False)
        return
    target,reason,reporter,gid,gname,created=row
    embed=discord.Embed(title=f"Evidence Report R-{int(raw):06d}", color=discord.Color.orange())
    embed.add_field(name="Target User ID",value=f"`{target}`",inline=True)
    embed.add_field(name="Reporter ID",value=f"`{reporter}`",inline=True)
    embed.add_field(name="Reason",value=reason,inline=False)
    embed.add_field(name="Server",value=f"{gname}\nID: {gid or '—'}",inline=False)
    embed.add_field(name="Recorded at (UTC)",value=created,inline=False)
    await ctx.reply(embed=embed,mention_author=False)

@bot.command(name="history")
async def history(ctx, user_id: str):
    if ctx.author.id != OWNER_ID or OWNER_ID == 0:
        await audit(ctx, "history", user_id, "unauthorized")
        return
    await audit(ctx, "history", user_id)
    with db() as con:
        rows=con.execute("""SELECT username,global_name,guild_nick,observed_at,guild_id
        FROM observed_names WHERE user_id=? ORDER BY id DESC LIMIT 12""",(user_id,)).fetchall()
    if not rows:
        await ctx.reply("No observed name history recorded yet. History is prospective, not retroactive.", mention_author=False)
        return
    lines=[]
    for username,global_name,nick,when,gid in rows:
        lines.append(f"`{when}` — username: **{username}** | display: **{global_name or '—'}** | nick: **{nick or '—'}** | guild: `{gid or '—'}`")
    await ctx.reply("\n".join(lines)[:1900], mention_author=False)

@bot.command(name="audit")
async def audit_cmd(ctx):
    if ctx.author.id != OWNER_ID or OWNER_ID == 0:
        await audit(ctx, "audit", "", "unauthorized")
        return
    with db() as con:
        rows=con.execute("""SELECT command,target_id,guild_name,occurred_at,outcome
        FROM command_audit WHERE executor_id=? ORDER BY id DESC LIMIT 10""",(str(OWNER_ID),)).fetchall()
    if not rows:
        await ctx.reply("No command audit entries yet.", mention_author=False); return
    text="\n".join(f"`{t}` **.{c}** target `{uid or '—'}` in **{g}** ({o})" for c,uid,g,t,o in rows)
    await ctx.reply(text[:1900], mention_author=False)

@bot.command(name="help")
async def help_cmd(ctx):
    if ctx.author.id != OWNER_ID:
        return
    await ctx.reply("`.profile USER_ID` — profile report\n`.report USER_ID reason` — create a local evidence record (not auto-submitted)\n`.reportview R-000001` — view a report record\n`.history USER_ID` — bot-observed name history\n`.audit` — recent owner command audit", mention_author=False)


async def health(request):
    return web.json_response({"status": "ok", "service": "davidreporter"})


async def main():
    if not TOKEN or OWNER_ID == 0:
        raise RuntimeError("Missing DISCORD_TOKEN or OWNER_ID")

    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.getenv("PORT", "10000"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"HTTP health server listening on port {port}")

    try:
        await bot.start(TOKEN)
    finally:
        await bot.close()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
