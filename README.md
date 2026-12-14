# david02255 — Owner-only Discord Profile Reporter

Standalone Discord bot project. Does not modify or depend on any existing repository.

## Commands
- `.profile USER_ID` — profile report: current username/display name when API-accessible, account creation timestamp derived from snowflake, age, execution time, guild context, executor ID.
- `.report USER_ID reason` — creates one local evidence/report record and returns a reference such as `R-000001`. It does **not** submit to Discord Trust & Safety.
- `.reportview R-000001` — view a stored report record.
- `.history USER_ID` — name/nickname observations recorded by this bot going forward.
- `.audit` — recent command audit rows.
- `.help` — commands.

## Important API limits
Discord does **not** expose a user's complete historical usernames or exact historical name-change timestamps through its standard API. This bot records names it observes from events after it is installed and running; it cannot backfill older changes. A user's server nickname is only visible in shared guild context with the required member intent/permissions. The report labels unavailable data rather than fabricating it.

## Setup
1. Create a new Discord application and bot at https://discord.com/developers/applications.
2. Enable **Message Content Intent** and **Server Members Intent** as needed in the Bot settings.
3. Invite it to each server where you have permission to add bots. Grant only required permissions (View Channels, Send Messages, Embed Links; no Administrator needed).
4. Set environment variables:
   - `DISCORD_TOKEN`: bot token (never commit it)
   - `OWNER_ID`: your numeric Discord user ID
   - `DATABASE_PATH`: SQLite path (default local file)
5. Install/run:
   ```bash
   pip install -r requirements.txt
   python bot.py
   ```
6. For Render, create a **Background Worker** from this repository, build `pip install -r requirements.txt`, start `python bot.py`, and add the environment variables. Use a persistent disk or managed database if you need SQLite audit/history to survive restarts; ephemeral worker storage may be lost.

## Security
- Owner check is based on the numeric `OWNER_ID`, not server roles.
- Unauthorized attempts are denied and logged locally.
- Keep the bot token private; rotate it immediately if exposed.
- This is an informational profile reporter, not a covert surveillance tool.
