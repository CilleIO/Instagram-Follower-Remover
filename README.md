# Instagram Bot Follower Remover

Automatically detects and removes bot followers from your Instagram account using your official data export. It works by identifying accounts that followed you in a tight time window (a bot wave) and bulk-removing them while mimicking human behaviour to avoid rate limits.

## How it works

1. You export your Instagram data as JSON
2. The script finds the bot wave by detecting a large gap between your real followers and a sudden cluster of new ones
3. It logs into Instagram via the private API and removes each bot one by one with randomised delays

## Requirements

- Python 3.10+
- [instagrapi](https://github.com/subzeroid/instagrapi)

```bash
pip install instagrapi
```

## Setup

### 1. Export your Instagram follower data

1. Open Instagram → **Settings** → **Your activity** → **Download your information**
2. Select **Some of your information** → check **Followers and following**
3. Set format to **JSON**, then request the download
4. Once ready, download and unzip the archive
5. Find the files named `followers_1.json`, `followers_2.json`, etc.

### 2. Add the JSON files

Create a `json/` folder next to the script and place your follower export files inside it:

```
follower-remover/
├── remove_bots.py
└── json/
    ├── followers_1.json
    └── followers_2.json
```

### 3. Run the script

```bash
python remove_bots.py
```

The script will:
1. Analyse your follower data and show you the detected bot wave
2. Ask if you want a dry run first (recommended — no changes are made)
3. Prompt for your Instagram username and password
4. Handle 2FA if your account requires it
5. Remove the bots with randomised delays to avoid Instagram rate limits

## Rate limiting

The script removes one account at a time with a random 3–7 second delay between each removal, and pauses for 2 minutes every 50 removals. This keeps activity within Instagram's limits. If you still hit rate limit errors, wait 30–60 minutes before rerunning — it will restart from the beginning of the list.

## Notes

- Your session is saved locally as `.session_<username>.json` so you only need to log in once
- The `json/` folder and session file are excluded from git via `.gitignore` — your data stays local
- The bot detection threshold is a **1-hour gap** between follower timestamps. If your situation is different, adjust the `gap_seconds` parameter in `detect_bot_wave()` in the script
