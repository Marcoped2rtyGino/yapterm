<img src="yapterm_icon.png" width="128" alt="yapterm icon">

# yapterm

An unofficial terminal client for Yapin’, for Linux, macOS and Windows, no GUI needed. Not affiliated with or endorsed by Yapin’.

> **Warning:** Yapin’s Terms of Service restrict automating normal user accounts outside the official bot API. Read them before using this client. You use it at your own risk. It is meant for manual use only: no spam, bots or scraping.

## Features

- Servers, channels, DMs and group chats
- Send, reply, edit, delete, reactions, mentions
- Unread and mention counters (experimental)
- Line mode (`yapterm.py`) or panel interface (`yaptui.py`)

Not supported: voice, uploading attachments.

## Requirements

Python 3. On Linux and macOS no extra packages are needed. On Windows, the panel interface needs `py -m pip install windows-curses`.

## Setup

You need two values from your own browser session.

1. **API key.** Open the site, press F12, go to Network, click any request to `api.yapper.website` and copy the `apikey` request header.
2. **Refresh token.** Open a **private window**, open F12 → Network, enable log persistence, then log in. Open the `token?grant_type=password` POST request and copy `refresh_token` from the response. Close the window **without logging out**.

Then, on Linux or macOS:

```bash
read -rs YAP_APIKEY; export YAP_APIKEY   # paste the API key, press Enter
python3 yaptui.py                        # or: python3 yapterm.py
```

On Windows (PowerShell):

```powershell
$env:YAP_APIKEY = Read-Host "API key"
py yaptui.py
```

The refresh token is asked only once and saved in `~/.yapterm_session`.

> **Keep your token private.** The refresh token and `~/.yapterm_session` give access to your account. Never share them, paste them in an issue or commit them.

## Commands

| Command | Action |
|---|---|
| `/r N text` | Reply to message #N |
| `/e N text` | Edit your message #N |
| `/d N` | Delete your message #N |
| `/+ N emoji` | Add a reaction |
| `/- N emoji` | Remove your reaction |
| `/more` | Load older messages |
| `/help` | Show help |
| `/q` | Back to the list (line mode only) |

In the panel interface: **Tab** switches panel, **arrows + Enter** open, **PgUp/PgDn** scroll, **Ctrl+C** quits.

## Known limitations

- Opening a channel does not mark it as read on the website.
- The client relies on undocumented endpoints, so it can break at any time.

## License

GPL-3.0. See [LICENSE](LICENSE).
