"""Run from the root with: python3 -B -m unittest discover -s pack/saltimbocca-guide"""

from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import verify

LANDING = f"{verify.LAVENDER}/entries/{verify.BOOK}/landing_page.md"
RECIPE = f"data/{verify.NS}/recipe/{verify.BOOK}.json"


def write_zip(path, files):
    with ZipFile(path, "w") as jar:
        for name, body in files.items():
            jar.writestr(name, body)


class GuideTests(unittest.TestCase):
    def setUp(self):
        self.files = {
            "fabric.mod.json": json.dumps({
                "schemaVersion": 1, "id": verify.MOD, "name": "Guide", "version": "0.2.0",
                "environment": "*", "depends": {**dict.fromkeys(verify.GUIDE_DEPS, "*"),
                                                "minecraft": verify.MC, "fabricloader": "*"},
            }).encode(),
            f"{verify.LAVENDER}/books/{verify.BOOK}.json": b'{"dynamic_book_name":{"text":"Guide"}}',
            LANDING: b'```json\n{"title":"Guide"}\n```\n[Entry](^saltimbocca:mortar)\n',
            LANDING.replace("landing_page", "mortar"): b'```json\n{"title":"Mortar","category":"hexalia"}\n```\nBody\n',
            f"{verify.LAVENDER}/categories/{verify.BOOK}/hexalia.md": b'```json\n{"title":"Hexalia"}\n```\nBody\n',
            RECIPE: json.dumps({
                "type": "minecraft:crafting_shapeless",
                "ingredients": [{"item": "minecraft:book"}, {"item": "minecraft:wheat_seeds"}],
                "result": {"id": verify.BOOK_ITEM, "components": {"lavender:book_id": verify.BOOK_ID}},
            }).encode(),
        }
        self.report = verify.Report()

    def test_valid_static_guide_with_unchecked_vanilla(self):
        refs = verify.validate_guide(self.files, self.report)
        verify.verify_references(refs, self.files, {}, self.report)
        self.assertFalse(self.report.errors, self.report.errors)
        self.assertIn(("item", "minecraft:book"), self.report.skipped)
        self.assertGreater(self.report.checked["entries"], 1)

    def test_bad_metadata_links_pages_and_markup(self):
        self.files[LANDING] = (
            '```json\n{"title": "x", "title": "y"}\n```\n'
            '[missing](^saltimbocca:missing) [page](^saltimbocca:mortar#999)\n'
            '[unfinished](^saltimbocca:mortar\n'
            '<item;minecraft:Book> <recipe:hexalia:censer>\n;;;;;;\n;;;;;\n'
        ).encode()
        verify.validate_guide(self.files, self.report)
        for message in ("duplicate JSON key", "unknown link target", "out of range", "invalid internal link",
                        "invalid item ID", "malformed <recipe;", "write page breaks", "empty page 2"):
            with self.subTest(message=message):
                self.assertTrue(any(message in error for error in self.report.errors), self.report.errors)

    def test_wrong_category_and_book_component(self):
        path = f"{verify.LAVENDER}/entries/{verify.BOOK}/bad.md"
        self.files[path] = b'```json\n{"title": "x", "category": "missing"}\n```\nBody\n'
        recipe = json.loads(self.files[RECIPE])
        recipe["result"]["components"]["lavender:book_id"] = "saltimbocca:wrong"
        recipe["result"]["count"] = 2
        self.files[RECIPE] = json.dumps(recipe)
        verify.validate_guide(self.files, self.report)
        for message in ("unknown category saltimbocca:missing", "lavender:book_id", "exactly one guide"):
            self.assertTrue(any(message in error for error in self.report.errors), self.report.errors)

    def test_undeclared_namespace_is_reported_once(self):
        self.files[LANDING] += b"<item;extra:food> <recipe;extra:pot>\n"
        verify.validate_guide(self.files, self.report)
        self.assertEqual(len(self.report.errors), 1)
        self.assertIn("undeclared dependency extra (2 references", self.report.errors[0])

    def test_artifact_exact_then_stale(self):
        with TemporaryDirectory() as tmp:
            jar = Path(tmp) / "guide.jar"
            write_zip(jar, self.files)
            verify.verify_artifact(jar, self.files, self.report)
            self.assertFalse(self.report.errors, self.report.errors)
            changed = self.files | {LANDING: b"modified", "extra.txt": b"unexpected"}
            del changed[RECIPE]
            write_zip(jar, changed)
            verify.verify_artifact(jar, self.files, self.report)
            self.assertEqual(len(self.report.errors), 3)


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.report = verify.Report()

    def test_hash_identity_and_missing_pin(self):
        path = self.dir / "renamed.jar"
        write_zip(path, {"fabric.mod.json": '{"id":"camping"}'})
        good = hashlib.sha512(path.read_bytes()).hexdigest()
        pins = {("sha512", good): Path("camping.pw.toml")}
        with patch.object(verify, "load_pins", return_value=pins), ExitStack() as stack:
            archives = verify.pinned_archives([self.dir], {"camping"}, verify.ROOT, stack, self.report)
            self.assertIn("camping", archives)
        self.assertFalse(self.report.errors)
        with path.open("ab") as handle:
            handle.write(b"tampered")
        with patch.object(verify, "load_pins", return_value=pins), ExitStack() as stack:
            archives = verify.pinned_archives([self.dir], {"camping", "lavender"}, verify.ROOT, stack, self.report)
            self.assertFalse(archives)
        self.assertTrue(any("hash mismatch" in x for x in self.report.errors))
        self.assertTrue(any("missing Fabric JAR for lavender" in x for x in self.report.errors))

    def test_recipe_type_directory_and_asset_kind(self):
        path = self.dir / "content.jar"
        sources = {
            "data/mod/recipe/supported.json": '{"type":"minecraft:crafting_shaped"}',
            "data/mod/recipe/custom.json": '{"type":"mod:brewing"}',
            "data/mod/recipes/legacy.json": '{"type":"minecraft:crafting_shaped"}',
            "assets/mod/models/item/table.json": "{}",
        }
        write_zip(path, sources)
        refs = [verify.Reference(kind, key, "test.md:7") for kind, key in (
            ("recipe", "mod:supported"), ("recipe", "mod:custom"), ("recipe", "mod:legacy"),
            ("item", "mod:table"), ("block", "mod:table"), ("item", "minecraft:book"),
        )]
        with ZipFile(path) as jar:
            verify.verify_references(refs, {}, {"mod": verify.Archive(path, jar, set(sources))}, self.report)
        self.assertEqual(self.report.checked, {"item": 1, "recipe": 1})
        self.assertEqual(self.report.skipped, {("item", "minecraft:book")})
        self.assertEqual(len(self.report.errors), 3)
        for message in ("unsupported Lavender preview type", "legacy recipes/ path", "no block asset"):
            self.assertTrue(any(message in err for err in self.report.errors))

    def test_vanilla_client_requires_correct_version(self):
        path = self.dir / "vanilla.jar"
        sources = {"assets/minecraft/models/item/book.json": "{}", "data/minecraft/recipe/crafting_table.json": "{}"}
        write_zip(path, sources | {"version.json": '{"id":"1.21.2"}'})
        with ExitStack() as stack:
            self.assertIsNone(verify.vanilla_archive(path, stack, self.report))
        self.assertTrue(self.report.errors)
        write_zip(path, sources | {"version.json": '{"id":"1.21.1"}'})
        with ExitStack() as stack:
            report = verify.Report()
            archives = {"minecraft": verify.vanilla_archive(path, stack, report)}
            verify.verify_references([verify.Reference("item", "minecraft:bogus", "test")], {}, archives, report)
        self.assertFalse(report.skipped)
        self.assertTrue(any("no item asset" in err for err in report.errors))


if __name__ == "__main__":
    unittest.main()
