#!/usr/bin/env python3
"""Controlla la programmazione del Victoria Cinema (Modena) e manda una
notifica quando compare un nuovo evento speciale: premiere, anteprime, riedizioni,
anniversari, eventi live, ospiti in sala e gli eventi della pagina "Eventi".

Fonti:
  1. JSON pubblico della biglietteria Webtic (localId 5103): e' la fonte
     principale, se un evento e' li' e' gia' prenotabile.
  2. Pagina Eventi di victoriacinema.it: seconda fonte, cattura anche eventi
     che non sono film (es. "Pijiama Party").

Un solo avviso per film: tutte le versioni (Atmos, O.V., I.V., premiere...)
dello stesso film finiscono nella stessa notifica e non vengono riannunciate.

Solo libreria standard: nessuna dipendenza da installare.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

LOCAL_ID = 5103
WEBTIC_URL = (
    "https://secure.webtic.it/api/wtjsonservices.ashx"
    f"?localid={LOCAL_ID}&trackid=1&wtid=getFullScheduling"
)
SITE = "https://www.victoriacinema.it"
EVENTS_URL = f"{SITE}/content/eventi"
USER_AGENT = "cinema-victoria-alert/1.0 (monitor personale, 1 richiesta ogni 10 minuti)"
TZ = ZoneInfo("Europe/Rome")

STATE_FILE = Path(os.environ.get("STATE_FILE", Path(__file__).with_name("state.json")))
# Dopo quanti errori consecutivi di una fonte avvisare e far fallire il job.
# Evita allarmi per un singolo intoppo.
FAIL_AFTER = 3

# Parole nel titolo che rendono "speciale" un evento.
SPECIAL_PATTERNS = [
    r"premi[eè]re", r"anteprim", r"re-?release", r"riedizion", r"restaur",
    r"anniversari", r"\d+\s*°?\s*ann\b", r"\b4k\b", r"\blive\b", r"ospit",
    r"evento", r"marat", r"rassegn", r"special", r"party", r"talk",
    r"incontro", r"concert",
]
SPECIAL_RE = re.compile("|".join(SPECIAL_PATTERNS), re.IGNORECASE)
# Un film uscito da almeno 2 anni in programmazione e' una riedizione.
OLD_FILM_YEARS = 2

# Prefissi/suffissi da togliere per raggruppare le versioni dello stesso film.
NOISE_RE = re.compile(
    r"\b(premi[eè]re|anteprima|atmos|infinity vision|i\.?v\.?|o\.?v\.?|"
    r"re-?release|4k|dolby|imax|3d|2d|ospiti in sala|v\.?m\.?\s*\d+|vm\s*\d+|"
    r"original version|versione originale)\b",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------- util

def fetch(url: str, timeout: int = 30) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def norm(text: str) -> str:
    """Testo minuscolo, senza accenti, punteggiatura e parole di 'versione'."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = NOISE_RE.sub(" ", text)
    text = re.sub(r"\(\s*\)", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def same_film(a: str, b: str) -> bool:
    """Confronto tollerante tra due titoli gia' normalizzati."""
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    return len(short) >= 5 and short in long_


def is_special(title: str, year) -> tuple[bool, str]:
    m = SPECIAL_RE.search(title or "")
    if m:
        return True, m.group(0)
    try:
        y = int(year)
    except (TypeError, ValueError):
        y = 0
    if y and y <= datetime.now(TZ).year - OLD_FILM_YEARS:
        return True, f"film del {y}"
    return False, ""


def fmt_dt(iso: str) -> str:
    try:
        d = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    giorni = ["lun", "mar", "mer", "gio", "ven", "sab", "dom"]
    return f"{giorni[d.weekday()]} {d:%d/%m} ore {d:%H:%M}"


# ------------------------------------------------------------------ sorgenti

def parse_webtic(raw: str) -> list[dict]:
    data = json.loads(raw)
    sched = data["DS"]["Scheduling"]
    if isinstance(sched, str):
        sched = json.loads(sched)
    events = []
    for e in sched.get("Events", []):
        shows = []
        for day in e.get("Days") or []:
            for p in day.get("Performances") or []:
                shows.append({
                    "id": p.get("PerformanceId"),
                    "start": p.get("StartTime", ""),
                    "screen": p.get("ScreenName") or p.get("Screen") or "",
                })
        shows.sort(key=lambda s: s["start"])
        events.append({
            "event_id": e.get("EventId"),
            "title": (e.get("Title") or "").strip(),
            "original_title": (e.get("OriginalTitle") or "").strip(),
            "year": e.get("Year"),
            "shows": shows,
        })
    return events


EVENT_ITEM_RE = re.compile(
    r'<a href="(/event/[^"]+)"[^>]*>\s*(.*?)\s*</a>.*?class="data_uscita">\s*([^<]*?)\s*<',
    re.DOTALL,
)


def parse_site_events(page: str) -> list[dict]:
    out = []
    for href, title, date in EVENT_ITEM_RE.findall(page):
        out.append({
            "slug": href.rstrip("/").rsplit("/", 1)[-1],
            "url": SITE + href,
            "title": html.unescape(re.sub(r"\s+", " ", title)).strip(),
            "date": date.strip(),
        })
    return out


# ---------------------------------------------------------------- logica

def group_webtic(events: list[dict]) -> dict[str, dict]:
    """Raggruppa per film gli eventi speciali Webtic."""
    groups: dict[str, dict] = {}
    for e in events:
        special, why = is_special(e["title"], e["year"])
        if not special:
            continue
        key = norm(e["original_title"]) or norm(e["title"])
        g = groups.setdefault(key, {
            "key": key, "names": set(), "versions": [], "reasons": set(),
        })
        g["names"].update({norm(e["title"]), key})
        g["versions"].append(e)
        g["reasons"].add(why.lower())
    return groups


def film_display_name(group: dict) -> str:
    titles = [v["title"] for v in group["versions"]]
    clean = sorted(titles, key=lambda t: (bool(re.search(r"premi|atmos|o\.v|i\.v", t, re.I)), len(t)))
    return clean[0] if clean else group["key"]


def run(state: dict, webtic_raw: str | None, site_raw: str | None) -> tuple[list[dict], dict]:
    """Ritorna (nuovi avvisi, stato aggiornato). Funzione pura per i test."""
    known_films: dict = state.setdefault("films", {})
    known_site: dict = state.setdefault("site_events", {})
    known_eids: set = set(state.setdefault("webtic_event_ids", []))
    alerts: list[dict] = []
    now = datetime.now(TZ).isoformat(timespec="seconds")

    def film_already_known(names: set[str]) -> str | None:
        for k, info in known_films.items():
            for n in names:
                if any(same_film(n, m) for m in info.get("names", [k])):
                    return k
        for slug, info in known_site.items():
            for n in names:
                if same_film(n, info.get("norm", "")):
                    return "site:" + slug
        return None

    if webtic_raw is not None:
        events = parse_webtic(webtic_raw)
        for key, g in group_webtic(events).items():
            names = set(g["names"])
            match = film_already_known(names)
            new_eids = [v["event_id"] for v in g["versions"] if v["event_id"] not in known_eids]
            if match and not match.startswith("site:"):
                info = known_films[match]
                info["names"] = sorted(set(info.get("names", [])) | names)
                info["event_ids"] = sorted(set(info.get("event_ids", [])) | {v["event_id"] for v in g["versions"]})
                continue
            known_films[key] = {
                "names": sorted(names),
                "event_ids": sorted(v["event_id"] for v in g["versions"]),
                "first_seen": now,
                "title": film_display_name(g),
            }
            if match is None and new_eids:
                alerts.append({"kind": "film", "group": g, "reasons": sorted(g["reasons"])})
        known_eids |= {e["event_id"] for e in events}
        state["webtic_event_ids"] = sorted(known_eids)

    if site_raw is not None:
        for ev in parse_site_events(site_raw):
            if ev["slug"] in known_site:
                continue
            n = norm(ev["title"])
            match = film_already_known({n})
            known_site[ev["slug"]] = {"title": ev["title"], "norm": n, "date": ev["date"], "first_seen": now}
            # Gia' annunciato nello stesso giro come film Webtic?
            dup = any(same_film(n, m) for a in alerts if a["kind"] == "film" for m in a["group"]["names"])
            if match is None and not dup:
                alerts.append({"kind": "site", "event": ev})

    return alerts, state


# ---------------------------------------------------------------- messaggio

def render(alerts: list[dict]) -> tuple[str, str]:
    """Ritorna (titolo, corpo in Markdown)."""
    titles, parts = [], []
    for a in alerts:
        if a["kind"] == "film":
            g = a["group"]
            name = film_display_name(g)
            titles.append(name)
            lines = []
            for v in sorted(g["versions"], key=lambda v: (v["shows"][0]["start"] if v["shows"] else "")):
                shows = v["shows"]
                first = fmt_dt(shows[0]["start"]) if shows else "orari non ancora pubblicati"
                extra = f" (+{len(shows) - 1} altri spettacoli)" if len(shows) > 1 else ""
                link = (f"{SITE}/acquista/x/{LOCAL_ID}/{v['event_id']}/{shows[0]['id']}/"
                        if shows else f"{SITE}/victoria-cinema")
                lines.append(f"- **{v['title']}**: {first}{extra} · [prenota]({link})")
            parts.append(f"### {name}\n_{', '.join(a['reasons'])}_\n\n" + "\n".join(lines))
        else:
            ev = a["event"]
            titles.append(ev["title"])
            parts.append(f"### {ev['title']}\n_pagina Eventi, {ev['date']}_ · [dettagli]({ev['url']})")
    if len(titles) == 1:
        subject = "Victoria: " + titles[0]
        starts = [sh["start"] for a in alerts if a["kind"] == "film"
                  for v in a["group"]["versions"] for sh in v["shows"][:1]]
        if starts:
            subject += f" ({fmt_dt(min(starts))})"
    else:
        subject = f"Victoria: {len(titles)} nuovi eventi ({', '.join(titles[:3])}{'...' if len(titles) > 3 else ''})"
    footer = f"\n\n[Tutti gli eventi]({EVENTS_URL}) · [Orari]({SITE}/victoria-cinema)"
    return subject, "\n\n".join(parts) + footer


# ------------------------------------------------------------------- notifiche
# Ogni canale si attiva solo se le sue variabili d'ambiente sono presenti.
#   GitHub issue: GITHUB_TOKEN + GITHUB_REPOSITORY (automatici in Actions);
#                 si spegne con la variabile NOTIFY_GITHUB=0
#   ntfy:         NTFY_TOPIC (secret), NTFY_SERVER facoltativo
#   Telegram:     TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID (secret)

def _post(url: str, data: bytes, headers: dict) -> bytes:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT, **headers}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def plain(md: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1: \2", md)
    return re.sub(r"[*_#]+ ?", "", text)


def issue_payload(subject: str, md: str) -> dict:
    """La issue viene assegnata al proprietario del repo, letto a runtime da
    GITHUB_REPOSITORY_OWNER (nessun nome nel codice): cosi' e' "participating"
    e GitHub gli manda per email il commento con il contenuto."""
    payload = {"title": subject, "body": md}
    owner = os.environ.get("GITHUB_REPOSITORY_OWNER")
    if owner:
        payload["assignees"] = [owner]
    return payload


def notify_github(subject: str, md: str) -> bool:
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not (token and repo) or os.environ.get("NOTIFY_GITHUB", "1") == "0":
        return False
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
               "Content-Type": "application/json"}
    payload = issue_payload(subject, md)
    assignees = payload.pop("assignees", None)
    issue = json.loads(_post(f"https://api.github.com/repos/{repo}/issues",
                             json.dumps(payload).encode(), headers))
    if assignees:
        # Assegnazione come passo separato dopo la creazione.
        _post(f"https://api.github.com/repos/{repo}/issues/{issue['number']}/assignees",
              json.dumps({"assignees": assignees}).encode(), headers)
    # L'email dell'assegnazione contiene solo "Assigned": il commento porta
    # nell'email il testo completo con orari e link per prenotare.
    _post(f"https://api.github.com/repos/{repo}/issues/{issue['number']}/comments",
          json.dumps({"body": md}).encode(), headers)
    return True


def notify_ntfy(subject: str, md: str) -> bool:
    topic = os.environ.get("NTFY_TOPIC")
    if not topic:
        return False
    server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    links = re.findall(r"\(([^)]+/acquista/[^)]+)\)", md)
    headers = {"Title": subject.encode("utf-8").decode("latin-1", "ignore"),
               "Markdown": "yes", "Priority": "high", "Tags": "movie_camera"}
    if links:
        headers["Click"] = links[0]
    _post(f"{server}/{topic}", md.encode("utf-8"), headers)
    return True


def notify_telegram(subject: str, md: str) -> bool:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return False
    body = f"{subject}\n\n{plain(md)}"[:4000]
    _post(f"https://api.telegram.org/bot{token}/sendMessage",
          json.dumps({"chat_id": chat, "text": body, "disable_web_page_preview": True}).encode(),
          {"Content-Type": "application/json"})
    return True


def notify(subject: str, md: str) -> None:
    sent, errors = [], []
    for name, fn in (("github", notify_github), ("ntfy", notify_ntfy), ("telegram", notify_telegram)):
        try:
            if fn(subject, md):
                sent.append(name)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{name}: {exc}")
    print(f"Notifica inviata via: {', '.join(sent) or 'nessun canale configurato'}")
    if errors:
        print("Errori di invio: " + "; ".join(errors), file=sys.stderr)
    if not sent:
        raise RuntimeError("Nessuna notifica inviata")


# ---------------------------------------------------------------------- main

def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def try_fetch(name: str, url: str, state: dict) -> str | None:
    errors = state.setdefault("errors", {})
    last = None
    for _ in range(2):
        try:
            body = fetch(url)
            errors[name] = 0
            return body
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(5)
    errors[name] = errors.get(name, 0) + 1
    print(f"[{name}] errore ({errors[name]} di fila): {last}", file=sys.stderr)
    return None


def main() -> int:
    dry = "--dry-run" in sys.argv
    send = (lambda s, b: print(f"[dry-run] {s}\n{b}")) if dry else notify

    if "--test" in sys.argv:
        send(f"Victoria: notifica di prova {datetime.now(TZ):%d/%m %H:%M}",
             "Se leggi questo messaggio, gli alert del Victoria Cinema sono configurati correttamente.")
        return 0

    state = load_state()
    first_run = not state.get("initialized")

    webtic_raw = try_fetch("webtic", WEBTIC_URL, state)
    site_raw = try_fetch("site", EVENTS_URL, state)

    # Se il JSON Webtic cambia formato lo trattiamo come errore della fonte.
    if webtic_raw is not None:
        try:
            parse_webtic(webtic_raw)
        except Exception as exc:  # noqa: BLE001
            state["errors"]["webtic"] = state["errors"].get("webtic", 0) + 1
            print(f"[webtic] formato inatteso: {exc}", file=sys.stderr)
            webtic_raw = None
    if site_raw is not None and not parse_site_events(site_raw) and "Eventi" not in site_raw:
        state["errors"]["site"] = state["errors"].get("site", 0) + 1
        site_raw = None

    if first_run and webtic_raw is None:
        print("Primo avvio senza dati Webtic: riprovo al prossimo giro.", file=sys.stderr)
        return 1

    alerts, state = run(state, webtic_raw, site_raw)

    if first_run:
        state["initialized"] = datetime.now(TZ).isoformat(timespec="seconds")
        titles = sorted({f["title"] for f in state["films"].values()} | {s["title"] for s in state["site_events"].values()})
        send("Victoria: monitoraggio attivo",
             "Il monitoraggio è attivo: da ora ricevi una notifica per ogni nuovo evento speciale.\n\n"
             "Eventi speciali già in programma (non verranno riannunciati):\n\n"
             + "\n".join(f"- {t}" for t in titles))
    elif alerts:
        send(*render(alerts))
    else:
        print("Nessun nuovo evento speciale.")

    errors = state.get("errors", {})
    worst = max(errors.values() or [0])
    if worst == FAIL_AFTER:
        broken = ", ".join(k for k, v in errors.items() if v >= FAIL_AFTER)
        try:
            send("Victoria: monitoraggio in errore",
                 f"La fonte **{broken}** non risponde da {worst} controlli di fila. "
                 "Controlla i log in Actions: il formato potrebbe essere cambiato.")
        except Exception as exc:  # noqa: BLE001
            print(f"Avviso di errore non inviato: {exc}", file=sys.stderr)

    if not dry:
        save_state(state)
    return 1 if worst >= FAIL_AFTER else 0


if __name__ == "__main__":
    sys.exit(main())
