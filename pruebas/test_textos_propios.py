"""
Textos propios de las fichas (sitio/textos/<id>.<lang>.txt), 04/12/2026.

Lo que protege: el texto está escrito a mano, pero ninguna cifra puede salir de la
nada. Cada medida (A × B × C) y cada número suelto del texto tiene que aparecer
también en el RESTO de la ficha, que se genera desde el dataset verificado. Si un
operador cambia un límite y el texto queda viejo, esta prueba falla.

Límite conocido: un número suelto común (20, 10) puede aparecer en otra parte de la
ficha por otra razón. Las medidas completas, en cambio, se comprueban enteras.

Correr después de convert.py y build_site.py:
    python3 pruebas/test_textos_propios.py
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
TEXTS = ROOT / "sitio" / "textos"
SEG = {
    "en": {"air": "airlines", "rail": "trains", "ferry": "ferries"},
    "es": {"air": "aerolineas", "rail": "trenes", "ferry": "ferris"},
}

TRIPLE = re.compile(r"(\d+(?:[.,]\d+)?)\s*×\s*(\d+(?:[.,]\d+)?)\s*×\s*(\d+(?:[.,]\d+)?)")
NUMBER = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)(?![\w])")
KG = re.compile(r"(\d+(?:[.,]\d+)?)\s*kg\b")
CM = re.compile(r"(\d+(?:[.,]\d+)?)\s*cm\b")
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")

results = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))


def visible(fragment: str) -> str:
    fragment = re.sub(r"(?s)<(script|style|svg)\b.*?</\1>", " ", fragment)
    fragment = re.sub(r"</?span\b[^>]*>", "", fragment)   # las etiquetas en línea no separan palabras
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def split_page(page: str):
    """Devuelve (texto del bloque propio, texto visible del resto de la ficha)."""
    m = re.search(r'(?s)<section class="[^"]*tile--plain[^"]*"[^>]*>.*?</section>', page)
    if not m:
        return None, visible(page)
    return visible(m.group(0)), visible(page[:m.start()] + page[m.end():])


def triples(text: str) -> set:
    return {tuple(x.replace(",", ".") for x in t) for t in TRIPLE.findall(text)}


def numbers(text: str) -> set:
    # las fechas (2026-12-04) no cuentan: si no, "12" o "04" pasarían por estar en la fecha
    return {n.replace(",", ".") for n in NUMBER.findall(DATE.sub(" ", text))}


def units(rx, text: str) -> set:
    return {n.replace(",", ".") for n in rx.findall(text)}


def unsupported(block: str, rest: str) -> list:
    """Cifras del bloque que no aparecen en el resto de la ficha."""
    bad = [" × ".join(t) for t in triples(block) - triples(rest)]
    bad += sorted(numbers(block) - numbers(rest))
    # un peso tiene que aparecer como peso, y una medida suelta como medida
    bad += [f"{n} kg" for n in sorted(units(KG, block) - units(KG, rest))]
    bad += [f"{n} cm" for n in sorted(units(CM, block) - units(CM, rest) - numbers(rest))]
    return bad


def main() -> int:
    data = json.loads((PUBLIC / "operators.json").read_text(encoding="utf-8"))
    ops = {op["id"]: op for op in data["operators"]}
    files = sorted(TEXTS.glob("*.txt"))
    check("hay textos propios", bool(files))

    with_text = set()
    for f in files:
        oid, _, lang = f.stem.rpartition(".")
        with_text.add(oid)
        op = ops.get(oid)
        check(f"{f.name}: operador publicado", op is not None)
        if op is None:
            continue
        other = "es" if lang == "en" else "en"
        check(f"{f.name}: existe también en {other}", (TEXTS / f"{oid}.{other}.txt").exists())

        page_path = PUBLIC / ("" if lang == "en" else "es") / SEG[lang][op["type"]] / oid / "index.html"
        page = page_path.read_text(encoding="utf-8")
        block, rest = split_page(page)
        check(f"{f.name}: el bloque está en la ficha", block is not None)
        if block is None:
            continue

        src = f.read_text(encoding="utf-8").strip().split("\n\n")
        title = src[0].strip()
        check(f"{f.name}: título como h2", f">{html.escape(title, quote=False)}</h2>" in page
              or f">{html.escape(title)}</h2>" in page)
        check(f"{f.name}: todos los párrafos publicados",
              all(" ".join(p.split()) in block for p in src[1:]))
        check(f"{f.name}: nombra al operador", op["name"] in block)

        bad = unsupported(block, rest)
        check(f"{f.name}: toda cifra del texto está en el resto de la ficha", not bad, ", ".join(bad))

        # el bloque va después de asas y ruedas y antes de la prueba rápida
        i_plain = page.find('id="plain"')
        i_try = page.find("tile--try")
        check(f"{f.name}: va antes de la prueba rápida", i_try == -1 or i_plain < i_try)

    # sin texto propio, ninguna ficha lleva el bloque
    for oid, op in ops.items():
        if oid in with_text:
            continue
        for lang in ("en", "es"):
            p = PUBLIC / ("" if lang == "en" else "es") / SEG[lang][op["type"]] / oid / "index.html"
            if p.exists():
                check(f"{oid}.{lang}: sin bloque propio", "tile--plain" not in p.read_text(encoding="utf-8"))

    # la prueba detecta lo que dice: una medida inventada tiene que fallar
    sample = PUBLIC / "airlines" / "ryanair" / "index.html"
    if sample.exists():
        block, rest = split_page(sample.read_text(encoding="utf-8"))
        if block:
            check("sabotaje: medida inventada detectada", bool(unsupported(block + " 57 × 41 × 21 cm", rest)))
            check("sabotaje: número inventado detectado", bool(unsupported(block + " 37 airlines", rest)))
            check("sabotaje: peso cambiado detectado", bool(unsupported(block + " up to 12 kg", rest)))

    failed = [r for r in results if not r[1]]
    for name, ok, detail in results:
        if not ok:
            print(f"FALLA  {name}" + (f"  → {detail}" if detail else ""))
    print(f"{len(results) - len(failed)}/{len(results)} comprobaciones OK")
    if failed:
        return 1
    print("Todo bien.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
