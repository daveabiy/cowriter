import csv
import tempfile
import unittest
from pathlib import Path

import paper_suggest as ps


def write_csv(directory: Path, name: str, rows):
    with (directory / name).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "year", "title", "abstract"])
        w.writeheader()
        w.writerows(rows)


ROWS = [
    {"id": "https://openalex.org/W1", "year": "2016", "title": "Twin image removal in holographic phase retrieval",
     "abstract": "We remove the twin image in in-line holography using iterative phase retrieval."},
    {"id": "https://openalex.org/W2", "year": "2018", "title": "Deep learning for tomography",
     "abstract": "Neural networks reconstruct computed tomography slices."},
    {"id": "https://openalex.org/W3", "year": "2020", "title": "Flat field correction for X-ray imaging",
     "abstract": "Flat field correction removes detector artifacts from X-ray images."},
]


class PaperSuggestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        write_csv(self.dir, "2016.csv", ROWS[:2])
        write_csv(self.dir, "2020.csv", ROWS[2:])
        ps._CACHE.update({"sig": None, "index": None})

    def tearDown(self):
        self.tmp.cleanup()

    def test_ranking_and_bom(self):
        out = ps.suggest_papers(self.dir, r"The twin image in holography $x^2$ \cite{a}.", {}, limit=3)
        self.assertTrue(out["ok"])
        self.assertEqual(out["corpus_size"], 3)
        self.assertEqual(out["suggestions"][0]["id"], "https://openalex.org/W1")

    def test_cited_flag_and_exclude(self):
        bib = {"k1": {"title": "{Flat Field Correction for X-ray Imaging}"}}
        text = "flat field correction of detector images"
        out = ps.suggest_papers(self.dir, text, bib)
        top = out["suggestions"][0]
        self.assertTrue(top["cited"])
        self.assertEqual(top["bib_key"], "k1")
        out = ps.suggest_papers(self.dir, text, bib, exclude_cited=True)
        self.assertTrue(all(not s["cited"] for s in out["suggestions"]))

    def test_min_year_and_dismissed(self):
        text = "holography twin image flat field correction tomography"
        out = ps.suggest_papers(self.dir, text, {}, min_year=2019)
        self.assertEqual([s["year"] for s in out["suggestions"]], ["2020"])
        out = ps.suggest_papers(self.dir, text, {}, marks={"https://openalex.org/W1": "dismissed"})
        self.assertNotIn("https://openalex.org/W1", [s["id"] for s in out["suggestions"]])

    def test_missing_corpus(self):
        out = ps.suggest_papers(self.dir / "nope", "text", {})
        self.assertFalse(out["ok"])

    def test_latex_to_prose(self):
        prose = ps.latex_to_prose(r"See \cite{a} for $E=mc^2$ \textbf{holography} % hidden")
        self.assertIn("holography", prose)
        self.assertNotIn("hidden", prose)
        self.assertNotIn("mc", prose)

    def test_openalex_csv_schema_loading(self):
        # OpenAlex CSV export format: openalex_id, doi, title, abstract...
        csv_file = self.dir / "openalex_export.csv"
        with csv_file.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["openalex_id", "doi", "year", "title", "abstract"])
            w.writeheader()
            w.writerow({
                "openalex_id": "W12345678",
                "doi": "10.1038/sample",
                "year": "2023",
                "title": "Phase retrieval and absorption tomography",
                "abstract": "We study phase retrieval and absorption contrast tomography.",
            })
        papers = ps.load_corpus(csv_file)
        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0]["openalex_id"], "W12345678")
        self.assertEqual(papers[0]["id"], "https://openalex.org/W12345678")

    def test_bibliography_as_corpus_fallback(self):
        bib = {
            "paganin2002": {
                "title": "Simultaneous phase and amplitude extraction from a single defocused image of a homogeneous object",
                "year": "2002",
                "author": "David Paganin and S. C. Mayo",
                "journal": "J. Microsc.",
                "abstract": "We present a simple phase-retrieval algorithm for homogeneous samples.",
            }
        }
        # When no CSV files exist, suggest_papers indexes references.bib directly
        out = ps.suggest_papers(self.dir / "empty_dir", "Defocus imaging of homogeneous object", bib, include_bib=True)
        self.assertTrue(out["ok"])
        self.assertGreaterEqual(len(out["suggestions"]), 1)
        top = out["suggestions"][0]
        self.assertEqual(top["bib_key"], "paganin2002")
        self.assertTrue(top["from_bib"])
        self.assertTrue(top["cited"])


class ServerGlueTests(unittest.TestCase):
    def test_openalex_id_validation_and_marks(self):
        import server
        with self.assertRaises(ValueError):
            server.fetch_openalex_bibtex("https://openalex.org/../etc")
        with tempfile.TemporaryDirectory() as t:
            old = (server.PAPER_MARKS_FILE, server.STATE_DIR)
            server.STATE_DIR = Path(t)
            server.PAPER_MARKS_FILE = Path(t) / "paper_marks.json"
            try:
                server.set_paper_mark("ch1.tex", "W1", "relevant")
                self.assertEqual(server.load_paper_marks("ch1.tex"), {"W1": "relevant"})
                server.set_paper_mark("ch1.tex", "W1", "")
                self.assertEqual(server.load_paper_marks("ch1.tex"), {})
                with self.assertRaises(ValueError):
                    server.set_paper_mark("ch1.tex", "W1", "bogus")
            finally:
                server.PAPER_MARKS_FILE, server.STATE_DIR = old


if __name__ == "__main__":
    unittest.main()
