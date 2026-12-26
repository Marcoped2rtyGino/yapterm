#!/usr/bin/env python3
"""Unofficial terminal client: servers, channels and chat. Usage: python3 yapterm.py"""
import collections, threading, zlib, datetime, getpass, json, os, re, sys, urllib.error, urllib.parse, urllib.request, uuid

try:
    import readline  # line editing; not available on Windows
except ImportError:
    readline = None

if os.name == "nt":
    os.system("")  # enables ANSI colors in the Windows console

BASE = "https://api.yapper.website"
AUTH = "https://dnfkuqzddwvtdojzgmdm.supabase.co"
SESSION = os.path.expanduser("~/.yapterm_session")
KEY = os.environ.get("YAP_APIKEY") or sys.exit("Set the YAP_APIKEY environment variable")

login = None

def post(path, body, token=None, method=None):
    headers = {"apikey": KEY, "Content-Type": "application/json",
               "Prefer": "return=representation"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request((AUTH if path.startswith("/auth") else BASE) + path, None if body is None else json.dumps(body).encode(), headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read() or "null")
    except urllib.error.HTTPError as e:
        if e.code == 401 and token and login:
            rinnova()
            return post(path, body, login["access_token"], method)
        raise RuntimeError(f"Error {e.code} on {path}: {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"Network error: {e.reason}")

def rinnova():
    """Use the refresh token (asked only the first time) to get a new access token."""
    global login
    try:
        with open(SESSION) as f:
            refresh = f.read().strip()
    except FileNotFoundError:
        refresh = getpass.getpass("Refresh token: ").strip()
    login = None
    login = post("/auth/v1/token?grant_type=refresh_token", {"refresh_token": refresh})
    # The token changes on every use: save the new one, readable only by you
    with open(os.open(SESSION, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(login["refresh_token"])

def pulisci(t):
    # strip control characters, which could mess with the terminal
    return "".join(c for c in str(t) if c.isprintable() or c == "\n")

def tabella(t):
    """Compressed rows: c = columns, r = rows, d = repeated values, k = constants."""
    righe = []
    for r in t["r"]:
        x = dict(t.get("k", {}))
        for col, v in zip(t["c"], r):
            valori = t.get("d", {}).get(col)
            x[col] = valori[v] if valori is not None and isinstance(v, int) else v
        righe.append(x)
    return righe

def scegli(titolo, voci):
    print(f"\n== {titolo}")
    for i, (nome, _) in enumerate(voci, 1):
        print(f"{i:3}. {pulisci(nome)}")
    while True:
        s = input("Number (Enter: back): ").strip()
        if not s:
            return None
        if s.isdecimal() and 1 <= int(s) <= len(voci):
            return voci[int(s) - 1][1]

utenti = {}  # id -> username, filled while reading messages

def codifica(testo):
    """Turn @username into <@id>; unknown names stay as plain text."""
    def sostituisci(m):
        nome = m.group(1).rstrip(".")
        coda = m.group(1)[len(nome):]
        uid = next((i for i, u in utenti.items() if u.lower() == nome.lower()), None)
        if uid is None:
            q = urllib.parse.quote(nome)
            trovati = post(f"/rest/v1/profiles?username=eq.{q}&select=id,username&limit=1",
                           None, login["access_token"])
            if not trovati:
                return m.group(0)
            uid = trovati[0]["id"]
            utenti[uid] = trovati[0]["username"]
        return f"<@{uid}>{coda}"
    return re.sub(r"(?<![\w<])@([\w.]+)", sostituisci, testo)

def decodifica(testo):
    return re.sub(r"<@([0-9a-f-]{36})>", lambda m: "@" + utenti.get(m.group(1), m.group(1)[:8]), testo)

numeri, messaggi = {}, {}  # id -> number shown, number -> message
schermo = threading.Lock()

def carica(cid, prima=None):
    data = post("/rest/v1/rpc/channel_messages_v2",
                {"cid": cid, "before": prima, "lim": 30, "known": []}, login["access_token"])
    utenti.update({p["id"]: p["username"] for p in data.get("profiles", []) if p.get("username")})
    return data

def riga(m, data):
    nomi = {p["id"]: p.get("display_name") or p.get("username") for p in data.get("profiles", [])}
    uid = m.get("author_id")
    nome = pulisci(nomi.get(uid) or utenti.get(uid, "?"))
    testo = pulisci(decodifica(m.get("content") or ""))
    io = "@" + utenti.get(login["user"]["id"], "\0")
    testo = testo.replace(io, f"\033[1;33m{io}\033[0m")
    if m.get("reply_to_id"):
        testo = f"(reply to #{numeri.get(m['reply_to_id'], '?')}) {testo}"
    if m.get("attachment_path"):
        testo += pulisci(f" [file: {m.get('attachment_name')} https://files.yapper.website/{m['attachment_path']}]")
    if m.get("edited_at"):
        testo += " (edited)"
    conta = collections.Counter(r["emoji"] for r in data.get("reactions", []) if r["message_id"] == m["id"])
    if conta:
        testo += "  " + pulisci(" ".join(f"{e.split(':')[1] if e.startswith('<') else e} {n}" for e, n in conta.items()))
    colore = 31 + zlib.crc32(str(uid).encode()) % 6
    return f"#{numeri[m['id']]} [{m['created_at'][11:16]}] \033[{colore}m{nome}\033[0m: {testo}"

def mostra(data, solo_nuovi=False):
    righe = []
    for m in sorted(data["messages"], key=lambda m: m["created_at"]):
        nuovo = m["id"] not in numeri
        n = numeri.setdefault(m["id"], len(numeri) + 1)
        messaggi[n] = m
        if nuovo or not solo_nuovi:
            righe.append(riga(m, data))
    return righe

def aggiorna(cid, stop):
    while not stop.wait(5):
        try:
            with schermo:
                righe = mostra(carica(cid), solo_nuovi=True)
                if righe and not stop.is_set():
                    print("\r\033[K" + "\n".join(righe))
                    print("> " + (readline.get_line_buffer() if readline else ""), end="", flush=True)
        except RuntimeError:
            pass  # try again at the next round

AIUTO = """Type to send. Empty Enter: redraw. /q: back.
/r N text  reply      /e N text  edit      /d N  delete
/+ N emoji react   /- N emoji unreact
/more  older messages      /help"""

def comando(cid, testo):
    token, io = login["access_token"], login["user"]["id"]
    nuovo = {"id": str(uuid.uuid4()), "channel_id": cid, "author_id": io}
    parti = testo.split(" ", 2)
    cmd = parti[0]
    if cmd == "/help":
        print(AIUTO)
    elif cmd == "/more":
        if numeri:
            vecchio = min((messaggi[n] for n in messaggi), key=lambda m: m["created_at"])
            print("\n".join(mostra(carica(cid, vecchio["created_at"]), solo_nuovi=True)) or "Nothing older.")
    elif cmd in ("/r", "/e", "/d", "/+", "/-"):
        m = messaggi.get(int(parti[1])) if len(parti) > 1 and parti[1].isdecimal() else None
        if not m or (cmd != "/d" and len(parti) < 3):
            print(AIUTO)
        elif cmd == "/r":
            post("/rest/v1/messages?select=*",
                 {**nuovo, "content": codifica(parti[2]), "reply_to_id": m["id"]}, token)
        elif cmd == "/+":
            post("/rest/v1/reactions", {"message_id": m["id"], "user_id": io, "emoji": parti[2]}, token)
        elif cmd == "/-":
            e = urllib.parse.quote(parti[2])
            if not post(f"/rest/v1/reactions?message_id=eq.{m['id']}&user_id=eq.{io}&emoji=eq.{e}",
                        None, token, "DELETE"):
                print("No such reaction.")
        elif m.get("author_id") != io:
            print("You can only edit or delete your own messages.")
        elif cmd == "/e":
            ora = datetime.datetime.now(datetime.timezone.utc).isoformat()
            if not post(f"/rest/v1/messages?id=eq.{m['id']}",
                        {"content": codifica(parti[2]), "edited_at": ora}, token, "PATCH"):
                print("Not edited.")
        elif input("Delete this message? (y/N) ").lower() == "y":
            if not post(f"/rest/v1/messages?id=eq.{m['id']}", None, token, "DELETE"):
                print("Not deleted.")
    elif cmd.startswith("/"):
        print(AIUTO)
    else:
        post("/rest/v1/messages?select=*", {**nuovo, "content": codifica(testo)}, token)

def chat(cid):
    numeri.clear()
    messaggi.clear()
    print("\n".join(mostra(carica(cid))))
    print(AIUTO)
    stop = threading.Event()
    threading.Thread(target=aggiorna, args=(cid, stop), daemon=True).start()
    try:
        while True:
            testo = input("> ")
            if testo == "/q":
                return
            try:
                with schermo:
                    if testo:
                        comando(cid, testo)
                    righe = mostra(carica(cid), solo_nuovi=bool(testo))
                    if righe:
                        print("\n".join(righe))
            except RuntimeError as e:
                print(e)
    finally:
        stop.set()

def lista_dm(dati):
    """DMs and group chats: unnamed ones are labelled with the other members' names."""
    chat = tabella(dati["dm_channels"])
    nomi = {p["id"]: p.get("display_name") or p.get("username") for p in tabella(dati["profiles"])}
    membri = {c["id"]: [] for c in chat}
    for a, b in dati["dm_members"]:
        cid, uid = (a, b) if a in membri else (b, a)
        if cid in membri and uid != login["user"]["id"]:
            membri[cid].append(nomi.get(uid) or str(uid)[:8])
    chat.sort(key=lambda c: c.get("last_message_at") or "", reverse=True)
    return [(c.get("name") or ", ".join(membri[c["id"]]) or c["id"], c["id"]) for c in chat]

def main():
    rinnova()
    ora = datetime.datetime.now(datetime.timezone.utc).isoformat()
    dati = post("/rest/v1/rpc/bootstrap_v5",
                {"open_sid": None, "since": None, "unread_since": ora}, login["access_token"])
    server, canali = tabella(dati["servers"]), tabella(dati["channels"])
    while True:
        sid = scegli("Servers", [("Direct messages and groups", "dm")]
                     + [(s.get("name", s["id"]), s["id"]) for s in server])
        if sid is None:
            return
        lista = sorted((c for c in canali if c.get("server_id") == sid),
                       key=lambda c: c.get("position") or 0)
        titolo = "Channels"
        voci = [(f"{c.get('name', c['id'])} ({c.get('kind', '?')})", c["id"]) for c in lista]
        if sid == "dm":
            titolo, voci = "Direct messages and groups", lista_dm(dati)
        while True:
            cid = scegli(titolo, voci)
            if cid is None:
                break
            try:
                chat(cid)
            except RuntimeError as e:
                print(e)

if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print()
    except RuntimeError as e:
        sys.exit(str(e))
