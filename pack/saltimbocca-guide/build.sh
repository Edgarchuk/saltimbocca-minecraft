#!/usr/bin/env bash
set -euo pipefail

src=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd "$src/../.." && pwd)
out="$root/dist"
lavender="$src/assets/saltimbocca/lavender"
book="$lavender/entries/field_guide"
chrome=${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}
mode=${1:-all}
if [[ $# -gt 1 || ! $mode =~ ^(all|--jar-only|--screenshots)$ ]]; then
  printf 'Usage: %s [--jar-only|--screenshots]\n' "$0" >&2
  exit 2
fi
mkdir -p "$out"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

render_pdf() {
  local filename=$1 title=$2
  shift 2
  pandoc "$work/book.md" --standalone --from=markdown-implicit_figures --to=html5 \
    -M lang=ru -M "pagetitle=$title" --template="$src/print-template.html" \
    "$@" --output="$work/book.html"
  "$chrome" --headless --disable-gpu --no-pdf-header-footer --user-data-dir="$work/chrome" \
    --print-to-pdf="$work/$filename" "file://$work/book.html"
  [[ -s "$work/$filename" ]]
  mv "$work/$filename" "$out/$filename"
}

# Earlier in-game captures, deliberately separate from the current text edition.
shot() {
  local image="saltimbocca-guide-recipes-$1.png"
  if [[ ! -s "$out/$image" ]]; then
    printf 'Missing capture: %s\n' "$out/$image" >&2
    return 1
  fi
  # Copy to a space-free relative URL beside the HTML, leaving captures untouched.
  cp "$out/$image" "$work/$image"
  printf '::: {.capture}\n\n## %s\n\nАрхив пробной версии · Minecraft 1.21.1 · не снимок текущего справочника\n\n![%s](%s)\n\n:::\n\n' "$2" "$2" "$image"
}

if [[ $mode == --screenshots ]]; then
  {
    shot mortar 'Ступка и пестик'
    shot cauldron 'Малый котёл'
    shot censer-2 'Курильница'
    shot ritual-2 'Ритуальный стол'
    shot tea 'Чайник HerbalBrews'
    shot kitchen 'Кухня Farm & Charm'
    shot vineyard-2 'Винный пресс и бутылка'
    shot camp-2 'Снаряжение Camping'
  } > "$work/book.md"
  render_pdf saltimbocca-guide-screenshots.pdf 'Книга Сальтимбокки — архив игровых кадров'
  exit 0
fi

(cd "$src" && zip -q -X -r "$work/saltimbocca-guide.jar" fabric.mod.json assets data -x '*.DS_Store')
mv "$work/saltimbocca-guide.jar" "$out/saltimbocca-guide.jar"
if [[ $mode == --jar-only ]]; then exit 0; fi

metadata() {
  awk 'NR==1 {next} /^```$/ {exit} {print}' "$1"
}

body() {
  # Keep the prose from every game page. Readable names replace render-only
  # icons; recipe IDs are pointers, not simulated recipe cards.
  awk 'NR>1 && /^```$/ && !body {body=1; next} body {print}' "$1" | perl -pe '
    s/^;;;;;\s*$/\n/;
    s{<recipe;([^>]+)>}{*Раскладка в книге или EMI:* `$1`}g;
    s{<(?:item|block);(?:[^:>]+:)?([^>]+)>}{my $name = $1; $name =~ tr/_/ /; "*" . ucfirst($name) . "*"}ge;
    s{\]\(\^saltimbocca:([a-z0-9_]+)\)}{](#$1)}g;
  '
}

chapter() {
  local id=$1 file="$lavender/categories/field_guide/$1.md" title
  title=$(metadata "$file" | jq -er .title)
  printf '\n# %s {#%s .new-page}\n\n' "$title" "$id"
  body "$file"
}

entry() {
  local id=$1 file="$book/$1.md" title
  title=$(metadata "$file" | jq -er .title)
  printf '%s\n' "$id.md" >> "$work/included"
  printf '\n%s %s {#%s}\n\n' "${2:-##}" "$title" "$id"
  body "$file"
}

{
  printf '::: {.intro}\n'
  body "$book/landing_page.md"
  printf '\nЗдесь вместо значков — текстовые подписи, вместо сеток крафта — ID рецептов. Саму раскладку смотри в игровой книге или EMI.\n\n:::\n'
  printf 'landing_page.md\n' > "$work/included"

  chapter hexalia
  for id in hex_herbs mortar hex_mutation cauldron censer ritual hex_summoning hex_celestial hex_plants; do
    entry "$id"
  done

  chapter lets_do
  for id in do_farm kitchen tea do_corn do_bakery vineyard do_brewery do_meadow do_smoker \
    do_fishing do_wok do_dinner camp do_wild do_beach do_landscape do_structures do_building do_pottery; do
    entry "$id"
  done

  chapter photography
  for id in ex_camera ex_film ex_print ex_display; do
    entry "$id"
  done

  entry sources '#'
} > "$work/book.md"

# A newly added article must be placed in the reading order, not silently omitted.
diff -u <(cd "$book" && printf '%s\n' *.md | LC_ALL=C sort) <(LC_ALL=C sort "$work/included")
render_pdf saltimbocca-guide-preview.pdf 'Книга Сальтимбокки — издание для чтения' --toc --toc-depth=2
