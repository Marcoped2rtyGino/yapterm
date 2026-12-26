#!/usr/bin/env python3
"""Panel interface for yapterm.py (keep both files in the same folder)."""
import datetime, locale, re, sys, textwrap, time
try:
    import curses
except ImportError:
    sys.exit("curses is missing. On Windows run: py -m pip install windows-curses")
import yapterm as yt

stato = ""

def avviso(*a, **k):
    global stato
    stato = " ".join(str(x) for x in a).replace("\n", " | ")

def leggi_dati():
    ora = datetime.datetime.now(datetime.timezone.utc).isoformat()
    return yt.post("/rest/v1/rpc/bootstrap_v5", {"open_sid": None, "since": None, "unread_since": ora},
                   yt.login["access_token"])

def non_letti(dati):
    """channel id -> (unread, mentions). Column names are guessed from their content."""
    ids = {c["id"] for k in ("channels", "dm_channels") for c in yt.tabella(dati[k])}
    out = {}
    for r in yt.tabella(dati["unread"]):
        cid = next((v for v in r.values() if isinstance(v, str) and v in ids), None)
        num = {k: int(v) for k, v in r.items() if isinstance(v, (int, float))}
        men = sum(v for k, v in num.items() if "mention" in k or "ping" in k)
        tot = sum(v for k, v in num.items() if "mention" not in k and "ping" not in k)
        if cid:
            out[cid] = (tot or 1, men)
    return out

def voci(dati, aperti, nuovi):
    """Sidebar rows: (label, kind, id)."""
    def segno(ids):
        n = sum(nuovi.get(i, (0, 0))[0] for i in ids)
        m = sum(nuovi.get(i, (0, 0))[1] for i in ids)
        return (f" @{m}" if m else "") + (f" ({n})" if n else "")
    canali = yt.tabella(dati["channels"])
    gruppi = [("dm", "Direct messages", yt.lista_dm(dati))]
    for s in yt.tabella(dati["servers"]):
        miei = sorted((c for c in canali if c.get("server_id") == s["id"]), key=lambda c: c.get("position") or 0)
        gruppi.append((s["id"], s.get("name", s["id"]), [(c.get("name", c["id"]), c["id"]) for c in miei]))
    out = []
    for gid, nome, figli in gruppi:
        out.append((("- " if gid in aperti else "+ ") + nome + segno([i for _, i in figli]), "gruppo", gid))
        if gid in aperti:
            out += [("   " + n + segno([i]), "canale", i) for n, i in figli]
    return out

def scrivi(win, y, x, testo, largo, attr=0):
    try:
        win.addnstr(y, x, yt.pulisci(testo).replace("\n", " "), max(largo, 0), attr)
    except curses.error:
        pass

def app(win):
    global stato
    curses.use_default_colors()
    for i in range(1, 7):
        curses.init_pair(i, i, -1)
    win.timeout(500)

    def chiedi(domanda):
        avviso(domanda)
        disegna()
        win.timeout(-1)
        k = win.get_wch()
        win.timeout(500)
        return str(k)

    yt.print, yt.input = avviso, chiedi
    dati = leggi_dati()
    nuovi = non_letti(dati)
    aperti, sel, cid, titolo, testo, scorri = set(), 0, None, "", "", 0
    righe, focus, ultimo, ultimi_dati = {}, "lista", 0, time.time()

    def aggiorna(prima=None):
        data = yt.carica(cid, prima)
        yt.mostra(data)
        visti = {m["id"] for m in data["messages"]}
        if data["messages"] and not prima:  # drop messages deleted elsewhere
            limite = min(m["created_at"] for m in data["messages"])
            for n, m in list(yt.messaggi.items()):
                if m["created_at"] >= limite and m["id"] not in visti:
                    del yt.messaggi[n]
                    righe.pop(n, None)
        for m in data["messages"]:
            righe[yt.numeri[m["id"]]] = re.sub(r"\x1b\[[0-9;]*m", "", yt.riga(m, data))

    def disegna():
        alto, largo = win.getmaxyx()
        lato = min(30, largo // 3)
        win.erase()
        lista = voci(dati, aperti, nuovi)
        inizio = max(0, sel - (alto - 3))
        for y, (nome, _, i) in enumerate(lista[inizio:inizio + alto - 2]):
            attr = curses.A_REVERSE if inizio + y == sel and focus == "lista" else 0
            if "@" in nome:
                attr |= curses.color_pair(3) | curses.A_BOLD
            elif "(" in nome or i == cid:
                attr |= curses.A_BOLD
            scrivi(win, y, 0, nome, lato - 1, attr)
        for y in range(alto - 2):
            scrivi(win, y, lato - 1, "|", 1)
        schermo = []
        for n in sorted(yt.messaggi, key=lambda n: yt.messaggi[n]["created_at"]):
            m = yt.messaggi[n]
            io = "@" + yt.utenti.get(yt.login["user"]["id"], "\0")
            colore = curses.color_pair(1 + yt.zlib.crc32(str(m.get("author_id")).encode()) % 6)
            if io in righe.get(n, ""):
                colore = curses.color_pair(3) | curses.A_BOLD
            for parte in righe.get(n, "").split("\n"):
                schermo += [(t, colore) for t in textwrap.wrap(parte, max(largo - lato - 1, 10))]
        fine = max(len(schermo) - scorri, 0)
        for y, (t, attr) in enumerate(schermo[max(fine - (alto - 3), 0):fine]):
            scrivi(win, y + 1, lato, t, largo - lato - 1, attr)
        scrivi(win, 0, lato, titolo or "Pick a channel", largo - lato - 1, curses.A_REVERSE)
        scrivi(win, alto - 2, 0, stato or "Tab: switch panel  Up/Down, Enter: open  PgUp/PgDn: scroll  /help  Ctrl+C: quit", largo - 1, curses.A_DIM)
        visibile = testo[-(largo - 4):]
        scrivi(win, alto - 1, 0, "> " + visibile, largo - 1)
        win.move(alto - 1, min(2 + len(visibile), largo - 1))
        win.refresh()

    while True:
        disegna()
        try:
            k = win.get_wch()
        except curses.error:
            k = None
        try:
            if k == "\t":
                focus = "testo" if focus == "lista" else "lista"
            elif k in (curses.KEY_UP, curses.KEY_DOWN) and focus == "lista":
                sel = max(0, min(sel + (1 if k == curses.KEY_DOWN else -1), len(voci(dati, aperti, nuovi)) - 1))
            elif k == curses.KEY_PPAGE:
                scorri += 10
            elif k == curses.KEY_NPAGE:
                scorri = max(0, scorri - 10)
            elif k in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                testo = testo[:-1]
            elif k in ("\n", "\r", curses.KEY_ENTER) and focus == "lista":
                nome, tipo, i = voci(dati, aperti, nuovi)[sel]
                if tipo == "gruppo":
                    aperti ^= {i}
                else:
                    cid, titolo, focus, scorri, stato = i, nome.strip(), "testo", 0, ""
                    yt.numeri.clear(); yt.messaggi.clear(); righe.clear()
                    nuovi.pop(cid, None)
                    aggiorna()
            elif k in ("\n", "\r", curses.KEY_ENTER) and cid and testo:
                invio, stato, scorri = testo, "", 0
                if invio == "/more" and yt.messaggi:
                    aggiorna(min(m["created_at"] for m in yt.messaggi.values()))
                    scorri = 10
                else:
                    yt.comando(cid, invio)
                    aggiorna()
                testo = ""
            elif isinstance(k, str) and k.isprintable() and focus == "testo":
                testo += k
            if cid and time.time() - ultimo > 5:
                ultimo = time.time()
                aggiorna()
            if time.time() - ultimi_dati > 30:
                ultimi_dati = time.time()
                dati = leggi_dati()
                nuovi = non_letti(dati)
                nuovi.pop(cid, None)
        except RuntimeError as e:
            avviso(e)
            ultimo = time.time()

if __name__ == "__main__":
    locale.setlocale(locale.LC_ALL, "")
    try:
        yt.rinnova()
        curses.wrapper(app)
    except (KeyboardInterrupt, EOFError):
        pass
    except RuntimeError as e:
        sys.exit(str(e))
