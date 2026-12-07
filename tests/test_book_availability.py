import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class BookAvailabilityTests(unittest.TestCase):
    def test_english_page_lists_only_verified_published_channels(self):
        text = (ROOT / "book.html").read_text(encoding="utf-8")

        for channel in (
            "Apple",
            "Barnes &amp; Noble",
            "Fable",
            "Gardners",
            "Kobo",
            "Smashwords",
            "Tolino",
            "Vivlio (for sale and library)",
            "BorrowBox",
            "OverDrive",
            "cloudLibrary",
        ):
            with self.subTest(channel=channel):
                self.assertIn(channel, text)

        self.assertNotIn("Hoopla", text)

    def test_spanish_page_lists_only_verified_published_channels(self):
        text = (ROOT / "es/book.html").read_text(encoding="utf-8")

        for channel in (
            "Apple",
            "Barnes &amp; Noble",
            "BorrowBox",
            "cloudLibrary",
            "Fable",
            "Kobo",
            "OverDrive",
            "Smashwords",
            "Tolino",
            "Vivlio (para venta y bibliotecas)",
        ):
            with self.subTest(channel=channel):
                self.assertIn(channel, text)

        self.assertNotIn("Hoopla", text)

    def test_author_confirmed_library_catalog_links_in_both_languages(self):
        for path in ("book.html", "es/book.html"):
            text = (ROOT / path).read_text(encoding="utf-8")
            with self.subTest(path=path):
                self.assertIn('href="https://catalog.willingboro.org/cgi-bin/koha/opac-detail.pl?biblionumber=104378"', text)
                self.assertIn('href="https://ebook.yourcloudlibrary.com/library/PalmBeachCountyLibrarySystem/search?query=tito%20needs%20a%20kidney"', text)
                self.assertIn("Willingboro Public Library", text)
                self.assertIn("Palm Beach County Library System", text)

    def test_library_confirmation_and_publisher_dates_are_separate(self):
        en = (ROOT / "book.html").read_text(encoding="utf-8")
        es = (ROOT / "es/book.html").read_text(encoding="utf-8")
        self.assertIn("December 7, 2026", en)
        self.assertIn("September 4, 2026", en)
        self.assertIn("7 de diciembre de 2026", es)
        self.assertIn("4 de septiembre de 2026", es)
        self.assertIn("no se ha confirmado la disponibilidad de la edición en español", es)
        self.assertIn("English ebook:", en)


if __name__ == "__main__":
    unittest.main()
