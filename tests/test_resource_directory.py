"""The Help & Support pages say exactly what the list of checked resources says."""
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import generate_resource_directory as g  # noqa: E402
from check_resource_data import publishable  # noqa: E402


def place(pid, org="nkf", need="peer_support", lang="en", status="verified", **more):
    return {"placement_id": pid, "organization_id": org, "need": need, "destination_url": f"https://www.kidney.org/{pid}?a=1&b=2", "destination_language": lang, "geography": "online",
            "verified_at": "2026-12-01", "source_url": f"https://www.kidney.org/{pid}", "status": status, **more}


class Directory(unittest.TestCase):
    def data(self, *places):
        return {"schema": "kidney-resource-placements-v1", "organizations": [{"organization_id": "nkf", "name": "Kidney <Org>", "official_url": "https://www.kidney.org/"}], "placements": list(places)}

    def test_the_committed_pages_are_what_the_list_says(self):
        for path, text in g.build().items():
            self.assertEqual(path.read_text(encoding="utf-8"), text, path)

    def test_every_checked_link_and_no_excluded_one_is_reachable(self):
        data = json.loads((ROOT / g.DATA).read_text())
        pages = {lang: (ROOT / name).read_text(encoding="utf-8") for lang, name in g.PAGES.items()}
        for p in data["placements"]:
            shown = f'href="{p["destination_url"]}"' in pages[p["destination_language"]]
            self.assertEqual(shown, p in publishable(data), p["placement_id"])

    def test_each_page_prefers_its_own_language_and_says_when_a_link_is_in_the_other(self):
        d = self.data(place("a-en"), place("a-es", lang="es"), place("b-en", need="dialysis_education"))
        en, es = g.body(d, "en"), g.body(d, "es")
        self.assertIn("/a-en?", en)
        self.assertNotIn("/a-es?", en)
        self.assertIn("/a-es?", es)
        self.assertNotIn("/a-en?", es)
        self.assertIn("(en inglés)</a>", es)
        self.assertNotIn("(in Spanish)", en)

    def test_an_excluded_one_is_not_shown_and_text_is_escaped(self):
        page = g.body(self.data(place("a-en"), place("b-en", status="excluded")), "en")
        self.assertNotIn("/b-en", page)
        self.assertIn("Kidney &lt;Org&gt;", page)
        self.assertIn("a=1&amp;b=2", page)

    def test_a_need_without_words_stops_the_build(self):
        with self.assertRaisesRegex(ValueError, "no words written for: something_new"):
            g.body(self.data(place("a-en", need="something_new")), "en")

    def test_a_new_link_keeps_the_rest_of_the_page(self):
        with tempfile.TemporaryDirectory() as t:
            root = pathlib.Path(t)
            (root / "data").mkdir()
            (root / "es").mkdir()
            (root / g.DATA).write_text(json.dumps(self.data(place("a-en"))))
            for path, text in g.build(root).items():
                path.write_text(text.replace("</head>", "<!-- kept --></head>"))
            (root / g.DATA).write_text(json.dumps(self.data(place("a-en"), place("c-en", need="dialysis_education"))))
            for text in g.build(root).values():
                self.assertIn("<!-- kept -->", text)
                self.assertIn("/c-en?", text)

    def test_both_languages_have_words_for_every_need_and_both_home_and_hub_pages_link_here(self):
        self.assertTrue(all(set(w) == {"en", "es"} and all(all(x) for x in w.values()) for w in g.NEEDS.values()))
        for page, link in (("index.html", "/help-and-support.html"), ("hub/index.html", "/help-and-support.html"), ("es/index.html", "/es/help-and-support.html"), ("es/hub/index.html", "/es/help-and-support.html")):
            self.assertIn(f'href="{link}"', (ROOT / page).read_text(encoding="utf-8"), page)


if __name__ == "__main__":
    unittest.main()
