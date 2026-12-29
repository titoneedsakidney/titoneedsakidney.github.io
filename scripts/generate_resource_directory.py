#!/usr/bin/env python3
"""Build the English and Spanish Help & Support pages from data/kidney-resource-placements.json.

    python3 scripts/generate_resource_directory.py            write both pages
    python3 scripts/generate_resource_directory.py --check    exit 1 when a page is not what the list says

Only verified placements are shown, grouped by what a person needs. The words for each need stand here once in both languages; a need without words stops the build, so nothing is published with a
description nobody wrote. The header, footer, metadata and sitemap come from the site's own scripts, which run after this one and keep their blocks when the list changes."""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_resource_data import publishable, validate  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = "data/kidney-resource-placements.json"
PAGES = {"en": "help-and-support.html", "es": "es/help-and-support.html"}
BEGIN, END = "<!-- RESOURCE DIRECTORY: BEGIN -->", "<!-- RESOURCE DIRECTORY: END -->"

# need: (heading, what the linked pages offer), in the order shown
NEEDS = {
    "general_questions": {"en": ("Ask a question about kidney disease", "A help line for patients, family members, and care partners."),
                          "es": ("Hacer una pregunta sobre la enfermedad renal", "Una línea de ayuda para pacientes, familiares y cuidadores.")},
    "peer_support": {"en": ("Talk with someone who has been through it", "Talk by phone with a trained mentor, a person who has been there. For patients and living donors."),
                     "es": ("Hablar con alguien que ya pasó por esto", "Habla por teléfono con un mentor capacitado, una persona que ya lo vivió. Para pacientes y donantes vivos.")},
    "igan_peer_support": {"en": ("Find support for IgA nephropathy", "Online support groups for people with IgA nephropathy and their care partners."),
                          "es": ("Encontrar apoyo para la nefropatía por IgA", "Grupos de apoyo en línea para personas con nefropatía por IgA y sus cuidadores.")},
    "caregiver_resources": {"en": ("Help for family and caregivers", "Information and tools for people who care for someone with kidney disease."),
                            "es": ("Ayuda para familiares y cuidadores", "Información y herramientas para quienes cuidan a una persona con enfermedad renal.")},
    "dialysis_education": {"en": ("Learn about dialysis", "An overview of dialysis, with definitions and tips."),
                           "es": ("Aprender sobre la diálisis", "Información general sobre la diálisis, con definiciones y consejos.")},
    "treatment_expenses": {"en": ("Get help with treatment costs", "Grants for people on dialysis or with a kidney transplant, for health care expenses that insurance does not cover. Eligibility rules apply."),
                           "es": ("Recibir ayuda con los gastos del tratamiento", "Subvenciones para personas en diálisis o con un trasplante de riñón, para gastos médicos que el seguro no cubre. Hay requisitos para recibirlas.")},
    "local_practical_help": {"en": ("Find help near you", "A search for local services such as food, bills, medical care, and support groups."),
                             "es": ("Encontrar ayuda cerca de ti", "Un buscador de servicios locales, como alimentos, pago de cuentas, atención médica y grupos de apoyo.")},
}
WORDS = {
    "en": {"title": "Help & Support — Tito Needs a Kidney", "h1": "Help &amp; Support", "home": "/includes/",
           "intro": "Choose the kind of help you are looking for. Each link goes straight to the page for that need on the organization's own website.",
           "note": "These organizations run their own programs and decide who can use them. A link here is not medical advice, and it does not mean they endorse this site or the book.",
           "checked": "Links last checked", "in": {"en": "", "es": " (in Spanish)"}},
    "es": {"title": "Ayuda y apoyo — Tito Necesita un Riñón", "h1": "Ayuda y apoyo", "home": "/includes_es/",
           "intro": "Elige el tipo de ayuda que buscas. Cada enlace va directo a la página sobre ese tema en el sitio de la propia organización.",
           "note": "Estas organizaciones dirigen sus propios programas y deciden quién puede usarlos. Un enlace aquí no es consejo médico ni significa que respalden este sitio o el libro.",
           "checked": "Última revisión de los enlaces", "in": {"en": " (en inglés)", "es": ""}},
}
MONTHS = {"en": "January February March April May June July August September October November December".split(),
          "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()}


def day(iso: str, lang: str) -> str:
    y, m, d = iso.split("-")
    name = MONTHS[lang][int(m) - 1]
    return f"{name} {int(d)}, {y}" if lang == "en" else f"{int(d)} de {name} de {y}"


def links_for(places: list[dict], lang: str) -> list[dict]:
    """The page's own language first; the other language's page of the same organization is left out when this one has its own."""
    own = {p["organization_id"] for p in places if p["destination_language"] == lang}
    return sorted((p for p in places if p["destination_language"] == lang or p["organization_id"] not in own), key=lambda p: (p["destination_language"] != lang, p["placement_id"]))


def body(data: dict, lang: str) -> str:
    places, names, w = publishable(data), {o["organization_id"]: o["name"] for o in data["organizations"]}, WORDS[lang]
    unknown = sorted({p["need"] for p in places} - set(NEEDS))
    if unknown:
        raise ValueError(f"no words written for: {', '.join(unknown)}")
    out = [BEGIN, f'    <h1>{w["h1"]}</h1>', f'    <p>{w["intro"]}</p>']
    for need, words in NEEDS.items():
        rows = links_for([p for p in places if p["need"] == need], lang)
        if not rows:
            continue
        heading, says = words[lang]
        out += ["", '    <section class="testimonial-summary">', f"      <h2>{html.escape(heading)}</h2>", f"      <p>{html.escape(says)}</p>", "      <ul>"]
        for p in rows:
            code = p["destination_language"]
            out.append(f'        <li><a href="{html.escape(p["destination_url"], quote=True)}" hreflang="{code}" data-evt="resource_{lang}_{p["placement_id"].replace("-", "_")}" '
                       f'data-evt-loc="help_and_support">{html.escape(names[p["organization_id"]])}{w["in"][code]}</a></li>')
        out += ["      </ul>", "    </section>"]
    oldest = min((p["verified_at"] for p in places), default=None)
    out += ["", '    <section class="callout">', f'      <p>{w["note"]}</p>'] + ([f'      <p>{w["checked"]}: {day(oldest, lang)}.</p>'] if oldest else []) + ["    </section>", "    " + END]
    return "\n".join(out)


def shell(lang: str) -> str:
    w = WORDS[lang]
    return f'''<!DOCTYPE html>
<html lang="{lang}">
<head>
  <!-- Google tag (gtag.js) -->
  <script src="/scripts/analytics-loader.js"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', 'G-JHT0DBJBHH', {{ transport_type: 'beacon' }});
  </script>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(w["title"])}</title>

  <!-- Google Fonts: Open Sans -->
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Open+Sans:wght@400;600;700&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="/assets/css/main.css" />
  <script src="/scripts/active-link.js" defer></script>
</head>
<body>
  <div data-include="{w["home"]}header.html"></div>
  <main class="content" id="main">
    {BEGIN}
    {END}
  </main>
  <div data-include="{w["home"]}footer.html"></div>
  <script src="/scripts/analytics.js" defer></script>
  <script src="/assets/js/lang-switch.js" defer></script>
</body>
</html>
'''


def build(root: Path = ROOT) -> dict[Path, str]:
    """{page: its text}. Everything outside the two markers of an existing page is kept, so the blocks the site's other scripts wrote stay."""
    data = json.loads((root / DATA).read_text(encoding="utf-8"))
    errors = validate(data)
    if errors:
        raise ValueError("; ".join(errors))
    out = {}
    for lang, name in PAGES.items():
        path = root / name
        text = path.read_text(encoding="utf-8") if path.exists() else shell(lang)
        found = re.compile(re.escape(BEGIN) + ".*?" + re.escape(END), re.S)
        if len(found.findall(text)) != 1:
            raise ValueError(f"{name}: expected one resource directory block")
        new = body(data, lang)
        out[path] = found.sub(lambda _: new, text)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    stale = {p: t for p, t in build().items() if not p.exists() or p.read_text(encoding="utf-8") != t}
    if args.check:
        for p in stale:
            print(f"{p.relative_to(ROOT)} is not what the list says; run scripts/generate_resource_directory.py")
        return 1 if stale else 0
    for p, t in stale.items():
        p.write_text(t, encoding="utf-8")
        print(f"wrote {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
