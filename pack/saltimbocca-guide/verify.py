#!/usr/bin/env python3
"""Read-only validation of the Saltimbocca Lavender guide (Python 3.11+)."""

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import re
import sys
import tomllib
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parent
MC = "1.21.1"
MOD = "saltimbocca_guide"
NS = "saltimbocca"
BOOK = "field_guide"
BOOK_ID = f"{NS}:{BOOK}"
BOOK_ITEM = "lavender:dynamic_book"  # Registered in code; no item model of this name.
LAVENDER = f"assets/{NS}/lavender"
BASE_PACKWIZ_MODS = {"camping", "exposure", "farm_and_charm", "herbalbrews", "vinery"}
# Neither mod is currently in packwiz. SHA-512 from the Modrinth version metadata.
EXTRA_PINS = {
    "hexalia": ("7YCANuYC", "8390bf30b46b812649f07c98586478e588f55ceeb5974b027eb09d98e0105e4f705f10902191cfdbb411947929111d949741cc3cac6680b4e86cf24dc715d108"),
    "lavender": ("gdB0WW0x", "5fe79ac7b8c150de305b317884d32b16c5d89c3b284f0d7ea4f2ded07e44750ac6a6e1b91993706700da0bf69329552a09e7476f6ed0d7911f7d425cb187c060"),
}
GUIDE_DEPS = BASE_PACKWIZ_MODS | EXTRA_PINS.keys()
# Vanilla serializers with preview builders in Lavender 0.1.15 RecipeFeature.
PREVIEWS = {f"minecraft:{kind}" for kind in (
    "crafting_shaped", "crafting_shapeless", "smelting", "blasting", "smoking",
    "campfire_cooking", "smithing_trim", "smithing_transform", "stonecutting",
)}
RESOURCE = re.compile(r"[a-z0-9_.-]+:[a-z0-9_.-]+(?:/[a-z0-9_.-]+)*")
HEADER = re.compile(r"\A```json\n(.*?)\n```\n(.*)\Z", re.S)
TAG_START = re.compile(r"<(item|block|recipe)(?=[;:>\s]|$)")
LINK = re.compile(r"\]\(\^([^\n)]*)(\)|(?=\n|$))")


def resource_id(value, namespace="minecraft"):
    if not isinstance(value, str):
        return None
    result = value if ":" in value else f"{namespace}:{value}"
    if not RESOURCE.fullmatch(result) or {".", ".."}.intersection(result.split(":", 1)[1].split("/")):
        return None
    return result


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON key(s): " + ", ".join(k for k, n in Counter(k for k, _ in pairs).items() if n > 1))
    return fields


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checked: Counter = field(default_factory=Counter)
    skipped: set[tuple[str, str]] = field(default_factory=set)

    def error(self, where, message):
        self.errors.append(f"{where}: {message}")

    def obj(self, raw, where):
        try:
            value = json.loads(raw, object_pairs_hook=unique_fields)
            if not isinstance(value, dict):
                raise ValueError("expected a JSON object")
            return value
        except (ValueError, UnicodeError) as exc:
            self.error(where, str(exc))
            return {}


@dataclass
class PageFile:
    path: str
    pages: int
    parent: str | None


@dataclass(frozen=True)
class Reference:
    kind: str
    id: str
    where: str


def read_page(raw, path, report, refs, links):
    try:
        match = HEADER.fullmatch(raw.decode("utf-8").replace("\r\n", "\n"))
    except UnicodeError as exc:
        report.error(path, str(exc))
        return None
    if not match:
        report.error(path, "expected a fenced ```json header on the first line")
        return None
    meta = report.obj(match[1], path)
    if not isinstance(meta.get("title"), str) or not meta["title"].strip():
        report.error(path, "title must be a non-empty string")
    if "icon" in meta:
        add_ref(refs, report, "item", meta["icon"], f"{path} (icon)")
    is_entry = path.startswith(f"{LAVENDER}/entries/")
    parent_field = "category" if is_entry else "parent"
    parent = None
    if parent_field in meta:
        parent = resource_id(meta[parent_field], NS)
        if not parent:
            report.error(path, f"invalid {parent_field} ID {meta[parent_field]!r}")
    associated = meta.get("associated_items", [])
    if not isinstance(associated, list) or (not is_entry and "associated_items" in meta):
        report.error(path, "associated_items must be a list on an entry")
    else:
        seen = set()
        for item in associated:
            key = add_ref(refs, report, "item", item, f"{path} (associated_items)")
            if key and key in seen:
                report.error(path, f"duplicate associated item {key}")
            seen.add(key)
    if "secret" in meta and type(meta["secret"]) is not bool:
        report.error(path, "secret must be a boolean")
    if "ordinal" in meta and type(meta["ordinal"]) is not int:
        report.error(path, "ordinal must be an integer")

    pages = [[]]
    for line_no, line in enumerate(match[2].splitlines(), start=match[1].count("\n") + 4):
        where = f"{path}:{line_no}"
        if line == ";;;;;":
            pages.append([])
            continue
        if re.fullmatch(r"\s*;{4,}\s*", line):
            report.error(where, "write page breaks as exactly ;;;;; on their own line")
        pages[-1].append(line)
        for start in TAG_START.finditer(line):
            kind = start[1]
            tag = re.match(r";([^<>]*)>", line[start.end():])
            if not tag:
                report.error(where, f"malformed <{kind};…> tag")
            else:
                add_ref(refs, report, kind, tag[1], where)
        for link in LINK.finditer(line):
            target, sep, number = link[1].partition("#")
            target_id = resource_id(target)
            if not link[2] or not target_id or (sep and not re.fullmatch(r"[1-9][0-9]{0,9}", number)):
                report.error(where, f"invalid internal link: ^{link[1]}")
            else:
                links.append((target_id, int(number) if sep else 1, where))
    for number, page in enumerate(pages, start=1):
        if not any(line.strip() for line in page):
            report.error(path, f"empty page {number}")
        if sum(line.count("<recipe;") for line in page) > 1:
            report.warnings.append(f"{path}: page {number} has multiple recipe cards; consider splitting it")
    return PageFile(path, len(pages), parent)


def add_ref(refs, report, kind, raw, where):
    key = resource_id(raw)
    if key is None:
        report.error(where, f"invalid {kind} ID {raw!r}")
    else:
        refs.append(Reference(kind, key, where))
    return key


def source_files(root):
    paths = [root / "fabric.mod.json"]
    for subtree in ("assets", "data"):
        paths.extend(p for p in (root / subtree).rglob("*") if p.is_file())
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(paths) if p.is_file()}


def validate_guide(files, report):
    def obj(path):
        if path not in files:
            report.error(path, "missing required resource")
            return {}
        return report.obj(files[path], path)

    meta = obj("fabric.mod.json")
    depends = meta.get("depends")
    if (type(meta.get("schemaVersion")) is not int or meta["schemaVersion"] != 1
            or meta.get("id") != MOD or meta.get("environment") != "*"):
        report.error("fabric.mod.json", f"expected schema 1, mod ID {MOD}, environment '*'")
    for field_name in ("name", "version"):
        if not isinstance(meta.get(field_name), str) or not meta[field_name].strip():
            report.error("fabric.mod.json", f"missing or invalid {field_name}")
    if not isinstance(depends, dict):
        report.error("fabric.mod.json", "depends must be an object")
        depends = {}
    for key in sorted(GUIDE_DEPS | {"minecraft", "fabricloader"}):
        if not isinstance(depends.get(key), str) or not depends[key].strip():
            report.error("fabric.mod.json", f"missing or invalid dependency {key}")
    if depends.get("minecraft") not in (MC, f"={MC}", f"~{MC}"):
        report.error("fabric.mod.json", f"expected Minecraft target {MC}")

    book_path = f"{LAVENDER}/books/{BOOK}.json"
    book = obj(book_path)
    name = book.get("dynamic_book_name")
    if not isinstance(name, dict) or not isinstance(name.get("text"), str) or not name["text"].strip():
        report.error(book_path, "dynamic_book_name must have non-empty text")
    if "display_completion" in book and type(book["display_completion"]) is not bool:
        report.error(book_path, "display_completion must be a boolean")
    recipe_path = f"data/{NS}/recipe/{BOOK}.json"
    recipe = obj(recipe_path)
    result = recipe.get("result")
    if (not isinstance(result, dict) or result.get("id") != BOOK_ITEM
            or not isinstance(result.get("components"), dict)
            or result["components"].get("lavender:book_id") != BOOK_ID):
        report.error(recipe_path, f"must produce {BOOK_ITEM} with lavender:book_id {BOOK_ID}")
    if isinstance(result, dict) and (type(result.get("count", 1)) is not int or result.get("count", 1) != 1):
        report.error(recipe_path, "must produce exactly one guide")
    ingredients = recipe.get("ingredients")
    expected_ingredients = [{"item": "minecraft:book"}, {"item": "minecraft:wheat_seeds"}]
    if (recipe.get("type") != "minecraft:crafting_shapeless"
            or ingredients not in (expected_ingredients, expected_ingredients[::-1])):
        report.error(recipe_path, "expected shapeless crafting: one book plus one wheat seeds")

    refs, links = [], []
    if isinstance(ingredients, list):
        for ingredient in ingredients:
            if isinstance(ingredient, dict):
                add_ref(refs, report, "item", ingredient.get("item"), recipe_path)
    groups = {"entries": {}, "categories": {}}
    for path, raw in files.items():
        if not path.endswith(".md"):
            continue
        for group, pages in groups.items():
            if not path.startswith(f"{LAVENDER}/{group}/"):
                continue
            prefix = f"{LAVENDER}/{group}/{BOOK}/"
            relative = path[len(prefix):-3]
            if not path.startswith(prefix) or ":" in relative or not (key := resource_id(relative, NS)):
                report.error(path, f"expected {prefix}<resource-path>.md")
                break
            if page := read_page(raw, path, report, refs, links):
                pages[key] = page
            break
    entries, categories = groups["entries"], groups["categories"]
    landing = entries.get(f"{NS}:landing_page")
    if not landing:
        report.error(book_path, "missing landing_page.md")
    elif landing.parent:
        report.error(landing.path, "landing page must not be assigned to a category")
    if not categories:
        report.error(book_path, "no categories found")
    for key in sorted(entries.keys() & categories.keys()):
        report.error(book_path, f"entry and category share ID {key}")
    for page in [*entries.values(), *categories.values()]:
        if page.parent and page.parent not in categories:
            report.error(page.path, f"unknown category {page.parent}")
    for key, page in categories.items():
        visited = {key}
        parent = page.parent
        while parent in categories:
            if parent in visited:
                report.error(page.path, "cyclic category ancestry")
                break
            visited.add(parent)
            parent = categories[parent].parent
    if "intro_entry" in book and resource_id(book["intro_entry"], NS) not in entries:
        report.error(book_path, f"unknown intro_entry {book['intro_entry']!r}")
    for target, number, where in links:
        if target in entries and target != f"{NS}:landing_page":
            if number > entries[target].pages:
                report.error(where, f"page {number} is out of range for {target}")
        elif target not in categories:
            report.error(where, f"unknown link target {target}")
    undeclared = defaultdict(list)
    for ref in refs:
        namespace = ref.id.split(":", 1)[0]
        if namespace not in depends and namespace != NS:
            undeclared[namespace].append(ref)
    for namespace, mentions in sorted(undeclared.items()):
        first = mentions[0]
        report.error(first.where, f"undeclared dependency {namespace} ({len(mentions)} references, e.g. {first.id})")
    report.checked.update(entries=len(entries), categories=len(categories), links=len(links),
                          pages=sum(p.pages for p in [*entries.values(), *categories.values()]))
    return refs


@dataclass(frozen=True)
class Pin:
    version_id: str
    algorithm: str
    digest: str


def load_pins(root):
    pins = {}
    for path in sorted((root.parent / "packwiz" / "mods").glob("*.pw.toml")):
        with path.open("rb") as handle:
            meta = tomllib.load(handle)
        if meta.get("pin") is True:
            download = meta["download"]
            pins[download["hash-format"], download["hash"]] = path
    if not pins:
        raise ValueError("could not find any packwiz download pins")
    return pins


@dataclass
class Archive:
    path: Path
    jar: ZipFile
    names: set[str]


def pinned_archives(directories, required, root, stack, report):
    packwiz = load_pins(root)
    special = {mod: Pin(version, "sha512", digest) for mod, (version, digest) in EXTRA_PINS.items()}
    algorithms = {algorithm for algorithm, _ in packwiz}
    found = {}
    seen = set()
    accepted = {}
    paths = sorted({path.resolve() for directory in directories for path in directory.iterdir()
                    if path.is_file() and path.suffix.lower() == ".jar"})
    for path in paths:
        with ZipFile(path) as jar:
            try:
                metadata = json.loads(jar.read("fabric.mod.json"), object_pairs_hook=unique_fields)
            except (KeyError, ValueError):
                # Not a usable candidate. If required, its ID will be reported missing.
                continue
        mod = metadata.get("id") if isinstance(metadata, dict) else None
        if not isinstance(mod, str) or mod not in required:
            continue
        seen.add(mod)
        if pin := special.get(mod):
            match = (pin.algorithm, file_hash(path, pin.algorithm))
            expected = match == (pin.algorithm, pin.digest)
            label = f"Modrinth version {pin.version_id}"
        else:
            match = next((digest for a in sorted(algorithms)
                          if (digest := (a, file_hash(path, a))) in packwiz), None)
            expected = match is not None
            label = "a pinned packwiz download"
        if not expected:
            report.error(path, f"{mod} hash mismatch (expected {label})")
            continue
        if mod in accepted:
            if accepted[mod] != match:
                report.error(path, f"multiple pinned builds for {mod}")
            continue
        accepted[mod] = match
        jar = stack.enter_context(ZipFile(path))
        found[mod] = Archive(path, jar, set(jar.namelist()))
    for mod in sorted(required - seen):
        report.error("JAR directories", f"missing Fabric JAR for {mod}")
    report.checked["pinned_jars"] = len(found)
    return found


def file_hash(path, algorithm):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, algorithm).hexdigest()


def vanilla_archive(path, stack, report):
    jar = stack.enter_context(ZipFile(path))
    names = set(jar.namelist())
    version = report.obj(jar.read("version.json"), path) if "version.json" in names else {}
    if (version.get("id") != MC or "assets/minecraft/models/item/book.json" not in names
            or "data/minecraft/recipe/crafting_table.json" not in names):
        report.error(path, f"expected a Minecraft {MC} client JAR with item models and recipe data")
        return None
    report.checked["vanilla_jars"] = 1
    return Archive(path, jar, names)


def verify_references(refs, files, archives, report):
    locations = defaultdict(list)
    for ref in refs:
        locations[(ref.kind, ref.id)].append(ref.where)
    for (kind, key), places in sorted(locations.items()):
        namespace, name = key.split(":", 1)
        where = places[0]
        arc = archives.get(namespace)
        if arc is None and namespace != NS:
            report.skipped.add((kind, key))
            continue
        names = files.keys() if arc is None else arc.names
        if kind == "recipe":
            path = f"data/{namespace}/recipe/{name}.json"
            if path not in names:
                old = f"data/{namespace}/recipes/{name}.json"
                detail = " (only legacy recipes/ path found)" if old in names else ""
                report.error(where, f"missing recipe {key}{detail}")
                continue
            recipe = report.obj(files[path] if arc is None else arc.jar.read(path), f"{where} -> {path}")
            serializer = resource_id(recipe.get("type"))
            if serializer not in PREVIEWS:
                report.error(where, f"recipe {key} has unsupported Lavender preview type {recipe.get('type')!r}; use instructions and icons")
                continue
            if "fabric:load_conditions" in recipe:
                report.warnings.append(f"{where}: recipe {key} is conditional; check the runtime datapack")
        else:
            path = (f"assets/{namespace}/models/item/{name}.json" if kind == "item"
                    else f"assets/{namespace}/blockstates/{name}.json")
            if path not in names and (kind, key) != ("item", BOOK_ITEM):
                report.error(where, f"no {kind} asset for {key} (expected {path})")
                continue
        report.checked[kind] += 1


def verify_artifact(path, files, report):
    with ZipFile(path) as jar:
        names = Counter(info.filename for info in jar.infolist() if not info.is_dir())
        for name, count in sorted(names.items()):
            if count > 1:
                report.error(path, f"duplicate JAR member {name}")
        for name in sorted(files.keys() - names.keys()):
            report.error(path, f"missing packaged file {name}")
        for name in sorted(names.keys() - files.keys()):
            report.error(path, f"unexpected packaged file {name}")
        for name in sorted(files.keys() & names.keys()):
            if names[name] == 1 and jar.read(name) != files[name]:
                report.error(path, f"packaged file differs from source: {name}")
    report.checked["artifact_files"] = len(names)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jars-dir", type=Path, action="append",
                        help="directory of pinned Fabric JARs; repeat to combine directories")
    parser.add_argument("--vanilla-jar", type=Path, help=f"optional Minecraft {MC} client JAR, to check vanilla references")
    parser.add_argument("--guide-jar", type=Path, help="optional built guide JAR, to compare against the source tree")
    args = parser.parse_args(argv)
    report = Report()
    try:
        files = source_files(ROOT)
        refs = validate_guide(files, report)
        with ExitStack() as stack:
            namespaces = {ref.id.split(":", 1)[0] for ref in refs} - {NS, "minecraft"}
            archives = pinned_archives(args.jars_dir, GUIDE_DEPS | namespaces, ROOT, stack, report) if args.jars_dir else {}
            if args.vanilla_jar and (vanilla := vanilla_archive(args.vanilla_jar, stack, report)):
                archives["minecraft"] = vanilla
            verify_references(refs, files, archives, report)
        if args.guide_jar:
            verify_artifact(args.guide_jar, files, report)
    except (OSError, ValueError, BadZipFile, KeyError) as exc:
        report.error("input", str(exc))
    for warning in report.warnings:
        print(f"WARN {warning}", file=sys.stderr)
    for error in report.errors:
        print(f"FAIL {error}", file=sys.stderr)
    print("Checked: " + ", ".join(f"{key}={count}" for key, count in sorted(report.checked.items())))
    if report.skipped:
        skipped = Counter((kind, key.split(":", 1)[0]) for kind, key in report.skipped)
        print("Unchecked unique references (no verified archive): " + ", ".join(
            f"{namespace}/{kind}={count}" for (kind, namespace), count in sorted(skipped.items())))
    if not args.guide_jar:
        print("Artifact comparison skipped (no --guide-jar).")
    print(f"{len(report.errors)} error(s), {len(report.warnings)} warning(s)")
    return int(bool(report.errors))


if __name__ == "__main__":
    raise SystemExit(main())
