"""GitHub Pages 公開ページ（site/）とワークフロー雛形のテスト。"""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "site"


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class SiteFilesTest(unittest.TestCase):
    def test_pages_exist(self):
        for rel in ("site/index.html", "site/download.html",
                    "site/assets/style.css", "site/assets/releases.js",
                    "site/.nojekyll", "site/README.md",
                    "docs/pages.yml.template"):
            self.assertTrue((ROOT / rel).exists(), rel)

    def test_index_content(self):
        html = read("site/index.html")
        for word in ("放置観賞", "ニマニマ", "download.html",
                     "latest-release", "qiita.com/zeropfac",
                     "note.com/pekokana", "docs/manual.md"):
            self.assertIn(word, html)

    def test_download_content(self):
        html = read("site/download.html")
        for word in ("StableStart-windows.zip", "StableStart.exe",
                     "127.0.0.1:8000/observe", "release-list",
                     "releases/latest", "Python 3.13"):
            self.assertIn(word, html)

    def test_no_external_resources(self):
        # CDN等の外部リソース読み込みはしない（リンクは可）
        for rel in ("site/index.html", "site/download.html"):
            html = read(rel)
            self.assertNotIn('<script src="http', html)
            self.assertNotIn('<link rel="stylesheet" href="http', html)
            self.assertNotIn('<img src="http', html)

    def test_releases_js_uses_api_and_fallback(self):
        js = read("site/assets/releases.js")
        self.assertIn("api.github.com/repos/", js)
        self.assertIn("pekokana/StableStart", js)
        self.assertIn("StableStart-windows.zip", js)
        self.assertIn("catch", js)
        # APIデータを innerHTML で入れない（XSS対策）
        self.assertNotIn("innerHTML", js)

    def test_pages_workflow_template(self):
        yml = read("docs/pages.yml.template")
        for word in ("actions/deploy-pages", "upload-pages-artifact",
                     "pages: write", "id-token: write",
                     '"site/**"', "workflow_dispatch", "path: site"):
            self.assertIn(word, yml)

    def test_release_template_links_pages(self):
        yml = read("docs/release-windows.yml.template")
        self.assertIn("pekokana.github.io/StableStart", yml)
        self.assertIn('tags: ["v*"]', yml)

    def test_procedure_documents_pages(self):
        doc = read("docs/release-procedure.md")
        for word in ("GitHub Pages", "pages.yml",
                     "pekokana.github.io/StableStart",
                     "Source", "GitHub Actions"):
            self.assertIn(word, doc)


if __name__ == "__main__":
    unittest.main()
