# PlayerCHEATSstats Discord Bot

Discord bot for the PlayerCHEATSstats Minecraft plugin. Designed to run in Termux.

## Current commands

- `/register nick` — link a Minecraft nickname to the Discord account that ran the command.
- `/unregister nick` — remove a linked nickname.
- `/stats channel` — administrator command; posts a player-selection panel in the chosen text channel.
- Selecting a player opens a private stats embed for administrators with **Manage Server** permission.

Nicknames are stored locally in SQLite (`bot_data.sqlite3`). The bot does not store Discord or Minecraft passwords.

## Important: Minecraft API bridge

The current PlayerCHEATSstats plugin exposes a Bukkit ServicesManager Java API, which is only accessible to plugins running inside the same Minecraft server. A separate bot running in Termux cannot call that internal API directly.

The bot is prepared for a small authenticated HTTP bridge in the Minecraft plugin:

```
GET /api/v1/stats/{minecraft_name}
Authorization: Bearer <PCS_API_TOKEN>
```

Expected JSON shape (matches the plugin's `CheatSuspicionScore` model):

```json
{
  "score": {
    "score": 42,
    "confidence": 76,
    "observations": 120,
    "calculatedAt": 1798000000000,
    "categories": {
      "MOVEMENT": {"score": 20, "confidence": 70, "observations": 40, "evidenceCount": 2},
      "COMBAT": {"score": 42, "confidence": 76, "observations": 80, "evidenceCount": 5}
    }
  }
}
```

**The HTTP bridge is not part of the current bot repository yet.** Until it is added to the Minecraft plugin and configured, the bot can register nicknames and post the selection panel, but it cannot retrieve live Minecraft statistics. Do not expose the bridge publicly without a firewall and a strong secret.

## Run in Termux

1. Install Python:
   ```bash
   pkg update -y
   pkg install python git -y
   ```
2. Clone the repository and enter it:
   ```bash
   git clone https://github.com/kaielk09/Botdc.git
   cd Botdc
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Create the private environment file:
   ```bash
   cp .env.example .env
   nano .env
   ```
   Paste your Discord bot token into `DISCORD_TOKEN`. Never commit `.env`.
5. Start:
   ```bash
   python bot.py
   ```

## Offline Termux tester (no Discord, no API)

The `mcatak.py` script generates up to 2,000 synthetic account records locally.
It does not connect to a Minecraft server, create real accounts, send packets,
or test live detection. The generated JSON fixture can be used by a future
local test adapter in the plugin.

Run in Termux:

```bash
pkg update -y
pkg install python git -y
git clone https://github.com/kaielk09/Botdc.git
cd Botdc
python mcatak.py
```

The script writes `mcatak_test_data.json` in the current directory. All names
and group identifiers are synthetic; they are not evidence that accounts share
an owner. Use a separate authorized plugin test adapter to test the detector.

## Discord setup

Create an application in the Discord Developer Portal, add a Bot user, and invite it with the `bot` and `applications.commands` scopes. Grant it View Channels, Send Messages, and Embed Links. Keep the bot token private.

Slash commands may take a little while to appear when global command registration is used. Setting `GUILD_ID` in `.env` registers commands to one test server immediately.

## Notes

- The panel lists up to 25 distinct linked nicknames per Discord server (Discord select-menu limit).
- Only members with **Manage Server** can use the posted selector.
- Stats are private to the administrator who selected the player.
- A suspicion score is a review-priority signal, not proof of cheating or an automatic punishment.
