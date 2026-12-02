import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import monitor  # noqa: E402


def ev(eid, title, orig, year="2026", shows=(("2026-12-16T00:01:00", 1),)):
    return {
        "EventId": eid, "Title": title, "OriginalTitle": orig, "Year": year,
        "Days": [{"Day": s[:10] + "T00:00:00", "Performances": [
            {"PerformanceId": pid, "StartTime": s, "ScreenName": "SALA 1"}]} for s, pid in shows],
    }


def webtic(events):
    return json.dumps({"DS": {"Scheduling": json.dumps({"LocalId": 5103, "Events": events})}})


def site(items):
    blocks = "".join(
        f'<div class="inprogrammazione" data-month="12"><div class="titolo">'
        f'<a href="/event/{slug}" title="{slug}">\n\t\t{title}\t\t</a></div>'
        f'<div class="data_uscita">\n\t\t{date}\t\t</div></div>'
        for slug, title, date in items)
    return f"<main><h1>Eventi</h1>{blocks}</main>"


BASE = [
    ev(7401, "Avengers: Doomsday", "Avengers: Doomsday"),
    ev(7386, "Premiere - Avengers: Doomsday", "Avengers: Doomsday", shows=(("2026-12-16T00:02:00", 10),)),
    ev(7383, "Premiere - Avengers: Doomsday I.V.", "Avengers: Doomsday", shows=(("2026-12-16T00:01:00", 11),)),
    ev(7384, "Premiere - (O.V.) Avengers: Doomsday", "Avengers: Doomsday"),
    ev(7519, "Buddy", "Buddy"),
    ev(7529, "Premiere - Shrek - 25° Anniversario", "Shrek", "2001"),
    ev(7512, "Shrek - 25° Anniversario", "Shrek", "2001"),
    ev(7528, "La Notte Delle Fragole - Ospiti In Sala", "La notte delle fragole"),
    ev(7517, "La Notte Delle Fragole", "La notte delle fragole"),
    ev(7408, "Die Hard", "Die Hard", "1988"),
    ev(7522, "Dune (Re-Release)", "Dune re-release", "2021"),
    ev(7472, "Dune - Parte Tre", "Dune: Part Three"),
]
SITE = [
    ("premiere-shrek-25-anniversario", "Premiere Shrek - 25mo anniversario", "03.12.2026"),
    ("ospiti-in-sala-la-notte-delle-fragole", "Ospiti in sala - La notte delle fragole", "05.12.2026"),
    ("pijiama-party", "Pijiama Party", "07.12.2026"),
    ("premiere-avengers-doomsday", "Premiere Avengers: Doomsday", "15.12.2026"),
]


class MonitorTest(unittest.TestCase):
    def baseline(self):
        alerts, state = monitor.run({}, webtic(BASE), site(SITE))
        return alerts, state

    def test_first_run_groups_one_alert_per_film(self):
        alerts, state = self.baseline()
        films = sorted(monitor.film_display_name(a["group"]) for a in alerts if a["kind"] == "film")
        self.assertEqual(len(films), 5, films)  # avengers, shrek, fragole, die hard, dune re-release
        self.assertNotIn("Buddy", films)
        site_only = [a["event"]["title"] for a in alerts if a["kind"] == "site"]
        self.assertEqual(site_only, ["Pijiama Party"])  # gli altri sono gli stessi film
        avengers = [a for a in alerts if a["kind"] == "film" and a["group"]["key"] == "avengers doomsday"][0]
        self.assertEqual(len(avengers["group"]["versions"]), 3)  # solo le premiere, non la versione normale

    def test_second_run_is_silent(self):
        _, state = self.baseline()
        alerts, _ = monitor.run(state, webtic(BASE), site(SITE))
        self.assertEqual(alerts, [])

    def test_new_version_of_known_film_is_silent(self):
        _, state = self.baseline()
        more = BASE + [ev(7382, "Premiere - Atmos Avengers: Doomsday I.V.", "Avengers: Doomsday")]
        alerts, _ = monitor.run(state, webtic(more), site(SITE))
        self.assertEqual(alerts, [])

    def test_new_premiere_alerts_once(self):
        _, state = self.baseline()
        more = BASE + [
            ev(7600, "Premiere - Avatar: Fire and Ash", "Avatar: Fire and Ash", shows=(("2026-12-18T20:00:00", 50),)),
            ev(7601, "Premiere - Atmos Avatar: Fire and Ash", "Avatar: Fire and Ash"),
        ]
        more_site = SITE + [("premiere-avatar", "Premiere Avatar: Fire and Ash", "18.12.2026")]
        alerts, state = monitor.run(state, webtic(more), site(more_site))
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["kind"], "film")
        subject, text = monitor.render(alerts)
        self.assertIn("Avatar", subject)
        self.assertIn("/acquista/x/5103/7600/50/", text)
        alerts, _ = monitor.run(state, webtic(more), site(more_site))
        self.assertEqual(alerts, [])

    def test_site_first_then_webtic_is_not_duplicated(self):
        _, state = self.baseline()
        s2 = SITE + [("premiere-zootropolis-2", "Premiere Zootropolis 2", "20.12.2026")]
        alerts, state = monitor.run(state, webtic(BASE), site(s2))
        self.assertEqual([a["kind"] for a in alerts], ["site"])
        w2 = BASE + [ev(7700, "Premiere - Zootropolis 2", "Zootropolis 2")]
        alerts, _ = monitor.run(state, webtic(w2), site(s2))
        self.assertEqual(alerts, [])

    def test_new_regular_film_is_ignored(self):
        _, state = self.baseline()
        alerts, _ = monitor.run(state, webtic(BASE + [ev(7800, "Un Film Qualunque", "Any Film")]), site(SITE))
        self.assertEqual(alerts, [])

    def test_render_markdown_and_plain(self):
        _, state = self.baseline()
        more = BASE + [ev(7600, "Premiere - Avatar 3", "Avatar 3", shows=(("2026-12-18T20:00:00", 50),))]
        alerts, _ = monitor.run(state, webtic(more), site(SITE))
        subject, md = monitor.render(alerts)
        self.assertEqual(subject, "Victoria: Premiere - Avatar 3 (ven 18/12 ore 20:00)")
        self.assertIn("[prenota](https://www.victoriacinema.it/acquista/x/5103/7600/50/)", md)
        self.assertIn("ven 18/12 ore 20:00", md)
        self.assertNotIn("**", monitor.plain(md))

    def test_notify_without_channels_fails(self):
        import os
        saved = {k: os.environ.pop(k) for k in list(os.environ)
                 if k in ("GITHUB_TOKEN", "GITHUB_REPOSITORY", "NTFY_TOPIC", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")}
        try:
            with self.assertRaises(RuntimeError):
                monitor.notify("x", "y")
        finally:
            os.environ.update(saved)

    def test_issue_assigned_to_repo_owner(self):
        import os
        old = os.environ.get("GITHUB_REPOSITORY_OWNER")
        os.environ["GITHUB_REPOSITORY_OWNER"] = "proprietario"
        try:
            self.assertEqual(monitor.issue_payload("t", "b")["assignees"], ["proprietario"])
        finally:
            if old is None:
                os.environ.pop("GITHUB_REPOSITORY_OWNER")
            else:
                os.environ["GITHUB_REPOSITORY_OWNER"] = old

    def test_source_down_keeps_state(self):
        _, state = self.baseline()
        alerts, state2 = monitor.run(state, None, site(SITE))
        self.assertEqual(alerts, [])
        self.assertIn("avengers doomsday", state2["films"])


if __name__ == "__main__":
    unittest.main()
