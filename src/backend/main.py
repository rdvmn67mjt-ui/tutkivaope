from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from docx import Document
from io import BytesIO
from zipfile import ZipFile
import xml.etree.ElementTree as ET
import re
import statistics
from collections import Counter
import os

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
        PageBreak,
    )
except Exception:
    colors = None


app = FastAPI(title="Textinator V5.2")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

ACCESS_PASSWORD = "1234"


# =========================
# BASIC SPLIT
# =========================

def split_words(text):
    return re.findall(r"\b[\wåäöÅÄÖ-]+\b", text.lower())


def split_sentences(text):
    return [s.strip() for s in re.split(r"[.!?]+", text) if s.strip()]


def split_paragraphs(text):
    return [p.strip() for p in text.split("\n") if p.strip()]


# =========================
# DOCX METADATA
# =========================

def read_docx_metadata(data):
    metadata = {
        "created": None,
        "modified": None,
        "revision": None,
        "total_time_minutes": None,
    }

    try:
        doc = Document(BytesIO(data))
        core = doc.core_properties
        metadata["created"] = str(core.created) if core.created else None
        metadata["modified"] = str(core.modified) if core.modified else None
        metadata["revision"] = core.revision
    except Exception:
        pass

    try:
        with ZipFile(BytesIO(data)) as z:
            if "docProps/app.xml" in z.namelist():
                xml = z.read("docProps/app.xml")
                root = ET.fromstring(xml)
                ns = {
                    "ep": "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
                }
                total = root.find("ep:TotalTime", ns)
                if total is not None and total.text:
                    raw_total = int(total.text.strip())
                    metadata["total_time_minutes"] = raw_total if raw_total <= 10000 else None
    except Exception:
        pass

    return metadata


# =========================
# FILE READ
# =========================

def read_docx_bytes(data):
    doc = Document(BytesIO(data))
    return "\n".join([p.text for p in doc.paragraphs if p.text.strip()])


def extract_text_from_bytes(filename, data):
    filename = filename.lower()
    if filename.endswith(".docx"):
        return read_docx_bytes(data)
    return data.decode("utf-8", errors="ignore")


# =========================
# TEXT TYPE DETECTION
# =========================

PERSONAL_TEXT_MARKERS = [
    "tet", "työelämään tutustuminen", "olin", "tein", "näin", "huomasin",
    "opin", "minä", "minun", "minulle", "minusta", "kokemus",
    "työpaikka", "harjoittelu", "vierailu", "päivän aikana"
]

ACADEMIC_TEXT_MARKERS = [
    "historia", "toinen maailmansota", "ensimmäinen maailmansota",
    "diktaattori", "hitler", "stalin", "mussolini", "ideologia",
    "fasismi", "natsismi", "kommunismi", "yhteiskunta", "politiikka",
    "valtio", "valta", "seuraukset", "syyt", "kehitys", "vaikutukset",
    "talous", "teollistuminen", "keskiaika", "antiikki", "vallankumous",
    "nationalismi", "imperialismi"
]


def detect_text_type(text):
    lowered = text.lower()

    personal_hits = sum(1 for m in PERSONAL_TEXT_MARKERS if m in lowered)
    academic_hits = sum(1 for m in ACADEMIC_TEXT_MARKERS if m in lowered)

    if academic_hits >= 3 and academic_hits > personal_hits:
        return {
            "type": "academic",
            "label": "Reaaliaineen / akateeminen essee",
            "personal_hits": personal_hits,
            "academic_hits": academic_hits,
            "experience_weighted": False,
            "note": "Kokemuksellisuutta ei painoteta tässä tekstityypissä, koska reaaliaineen esseessä henkilökohtaisia kokemuksia ei yleensä kuulu olla."
        }

    if personal_hits >= 3:
        return {
            "type": "personal",
            "label": "Kokemuksellinen / omaan havaintoon perustuva teksti",
            "personal_hits": personal_hits,
            "academic_hits": academic_hits,
            "experience_weighted": True,
            "note": "Kokemuksellisuutta painotetaan, koska tekstityyppi näyttää perustuvan omaan havaintoon tai kokemukseen."
        }

    return {
        "type": "general",
        "label": "Yleinen kouluteksti",
        "personal_hits": personal_hits,
        "academic_hits": academic_hits,
        "experience_weighted": False,
        "note": "Tekstityyppi ei ole selvästi kokemuksellinen, joten kokemuksellisuuden puutetta ei käytetä vahvana AI-signaalina."
    }


# =========================
# SYNTAX CORE
# =========================

SUBORDINATORS = ["että", "koska", "kun", "jos", "vaikka", "jotta"]


def has_finite(sentence):
    words = split_words(sentence)
    for w in words:
        if len(w) > 3 and w.endswith(("n", "t", "i", "vat", "vät", "tiin", "nut", "nyt")):
            return True
    return False


def syntax_analysis(text):
    sentences = split_sentences(text)

    if not sentences:
        return {
            "clean": 0,
            "ai": 0,
            "human": 0,
            "std": 0,
            "fragment_ratio": 0,
            "comma_control": 0
        }

    lengths = [len(split_words(s)) for s in sentences]
    std = statistics.stdev(lengths) if len(lengths) > 1 else 0

    sub = 0
    missing = 0

    for s in sentences:
        lowered = s.lower()
        for c in SUBORDINATORS:
            if c in lowered:
                sub += 1
                if "," not in s:
                    missing += 1

    comma_control = 6 if sub == 0 else max(0, 10 - (missing / sub) * 10)

    fragments = [s for s in sentences if not has_finite(s)]
    frag_ratio = len(fragments) / len(sentences)

    ai = (
        comma_control * 0.35
        + (9 if std < 4 else 4) * 0.35
        + (9 if frag_ratio == 0 else 3) * 0.30
    )

    clean = (
        comma_control * 0.4
        + max(0, min(10, 10 - abs(std - 6))) * 0.3
        + (10 - frag_ratio * 10) * 0.3
    )

    human = (
        (10 - comma_control) * 0.3
        + min(10, std) * 0.4
        + (frag_ratio * 10) * 0.3
    )

    return {
        "clean": round(clean, 1),
        "ai": round(ai, 1),
        "human": round(human, 1),
        "std": round(std, 2),
        "fragment_ratio": round(frag_ratio, 2),
        "comma_control": round(comma_control, 1)
    }


# =========================
# IMBALANCE ANALYSIS
# =========================

def imbalance_analysis(syntax, word_count, opening_score=0):
    raw = syntax["clean"] - syntax["human"]

    length_factor = min(1.0, word_count / 300)
    adjusted = raw * length_factor

    opening_boost = 0
    if opening_score >= 7:
        opening_boost = 1.0
    elif opening_score >= 5:
        opening_boost = 0.5

    final = adjusted + opening_boost

    if final >= 7:
        level = "erittäin vahva"
    elif final >= 5:
        level = "selkeä"
    elif final >= 3:
        level = "lievä"
    else:
        level = "normaali"

    return {
        "raw": round(raw, 1),
        "adjusted": round(adjusted, 1),
        "final": round(final, 1),
        "length_factor": round(length_factor, 2),
        "opening_boost": round(opening_boost, 1),
        "level": level
    }


# =========================
# CONCEPT ANALYSIS
# =========================

ACADEMIC_SUFFIXES = (
    "aatio", "uutio", "iteetti", "ismi", "logia", "grafia", "kratia",
    "fobia", "filia", "aalinen", "iivinen", "tiivinen", "llinen",
    "inen", "tio", "sio"
)

COMMON_FALSE_POSITIVES = {
    "ihminen", "nainen", "toinen", "sellainen", "tällainen", "millainen",
    "punainen", "sininen", "valkoinen", "entinen", "nykyinen",
    "koululainen", "oppilainen", "ensimmäinen", "viimeinen"
}

EXPLANATION_MARKERS = [
    "tarkoittaa", "tarkoitan", "eli", "toisin sanoen", "käytännössä",
    "esimerkiksi", "kuten", "voidaan ymmärtää", "merkitsee"
]


def is_academic_word(word):
    if len(word) < 8:
        return False
    if word in COMMON_FALSE_POSITIVES:
        return False
    return word.endswith(ACADEMIC_SUFFIXES)


def concept_analysis(text):
    words = split_words(text)
    sentences = split_sentences(text)

    if not words:
        return {
            "score": 0,
            "density": 0,
            "count": 0,
            "unique_count": 0,
            "examples": [],
            "teacher_questions": []
        }

    academic_words = [w for w in words if is_academic_word(w)]
    counts = Counter(academic_words)
    unique_academic = list(counts.keys())

    density = len(academic_words) / len(words)

    explanation_hits = 0
    for s in sentences:
        lowered = s.lower()
        if any(marker in lowered for marker in EXPLANATION_MARKERS):
            explanation_hits += 1

    explanation_ratio = explanation_hits / max(1, len(sentences))

    single_use = [w for w in unique_academic if counts[w] == 1]
    single_use_ratio = len(single_use) / max(1, len(unique_academic))

    raw_score = (
        min(10, density * 120) * 0.55
        + single_use_ratio * 10 * 0.25
        + (10 - min(10, explanation_ratio * 30)) * 0.20
    )

    examples = sorted(unique_academic, key=lambda w: counts[w], reverse=True)[:8]

    teacher_questions = [
        f"Mitä tarkoitat käsitteellä '{w}' tässä yhteydessä?"
        for w in examples[:3]
    ]

    if examples:
        teacher_questions.append("Selitä yksi tekstin vaikea käsite omin sanoin ilman lähdettä.")
        teacher_questions.append("Miten valitsemasi käsite liittyy tekstin pääväitteeseen?")

    return {
        "score": round(raw_score, 1),
        "density": round(density, 3),
        "count": len(academic_words),
        "unique_count": len(unique_academic),
        "examples": examples,
        "teacher_questions": teacher_questions
    }


# =========================
# EXPERIENCE ANALYSIS
# =========================

EXPERIENCE_MARKERS = [
    "minä", "minusta", "minulle", "minun", "itse", "muistan", "huomasin",
    "näin", "tein", "kysyin", "vastasin", "opin", "tunsin", "ajattelin",
    "kerran", "yhdellä tunnilla", "yksi oppilas", "yksi opettaja",
    "eräs", "tilanne", "silloin", "sen jälkeen", "välitunnilla",
    "luokassa", "käytävällä", "ruokalassa", "aamulla", "päivän aikana"
]

GENERIC_REFLECTIONS = [
    "opin", "huomasin", "ymmärsin", "kokonaisuutena", "työilmapiiri",
    "vaikutti", "tärkeää", "hyödyllinen", "sopisi", "raskasta",
    "mukavaa", "vaikeaa", "kiinnostavaa"
]

DETAIL_MARKERS = [
    "kerran", "yhdellä", "yksi", "eräs", "tietty", "nimeltä", "numero",
    "luokka", "välitunti", "ruokala", "käytävä", "moniste", "pulpetti",
    "koneelta", "toisesta luokasta", "aamulla", "iltapäivällä"
]


def experience_analysis(text):
    sentences = split_sentences(text)

    if not sentences:
        return {
            "score": 0,
            "personal_marker_count": 0,
            "detail_marker_count": 0,
            "generic_reflection_count": 0,
            "concrete_sentences": [],
            "teacher_questions": []
        }

    lowered_text = text.lower()

    personal_hits = sum(1 for marker in EXPERIENCE_MARKERS if marker in lowered_text)
    detail_hits = sum(1 for marker in DETAIL_MARKERS if marker in lowered_text)
    generic_hits = sum(1 for marker in GENERIC_REFLECTIONS if marker in lowered_text)

    concrete_sentences = []
    for s in sentences:
        s_low = s.lower()
        if any(marker in s_low for marker in DETAIL_MARKERS):
            concrete_sentences.append(s.strip())

    personal_ratio = personal_hits / max(1, len(sentences))
    detail_ratio = detail_hits / max(1, len(sentences))
    generic_ratio = generic_hits / max(1, len(sentences))

    lack_of_personal = max(0, 10 - personal_ratio * 8)
    lack_of_detail = max(0, 10 - detail_ratio * 10)
    generic_surface = min(10, generic_ratio * 8)

    score = (
        lack_of_personal * 0.35
        + lack_of_detail * 0.45
        + generic_surface * 0.20
    )

    teacher_questions = [
        "Kerro yksi konkreettinen tilanne, joka jäi tästä kokemuksesta mieleen.",
        "Mitä tapahtui yhdellä tietyllä tunnilla tai yhdessä tietyssä tilanteessa?",
        "Mitä teit itse, ja mitä joku toinen henkilö teki?",
        "Mikä kohta tekstistä perustuu omaan havaintoon eikä yleiseen kuvaukseen?"
    ]

    if len(concrete_sentences) == 0:
        teacher_questions.insert(
            0,
            "Tekstissä on vähän tarkkoja tilanteita. Pyydä kirjoittajaa täydentämään yksi todellinen esimerkki."
        )

    return {
        "score": round(score, 1),
        "personal_marker_count": personal_hits,
        "detail_marker_count": detail_hits,
        "generic_reflection_count": generic_hits,
        "concrete_sentences": concrete_sentences[:3],
        "teacher_questions": teacher_questions
    }


# =========================
# OPENING SENTENCE ANALYSIS
# =========================

GENERIC_OPENING_PATTERNS = [
    r"^.+\s+on\s+",
    r"^yksi\s+",
    r"^lisäksi\s+",
    r"^toisaalta\s+",
    r"^tämä\s+",
    r"^näin\s+",
    r"^historia\s+on\s+",
    r"^historiaa\s+",
    r"^yhteenvetona\s+",
    r"^lopuksi\s+",
    r"^on\s+tärkeää\s+",
    r"^voidaan\s+",
    r"^teksti\s+",
    r"^teoksessa\s+",
    r"^novellissa\s+",
    r"^kirjassa\s+",
]

GENERIC_OPENING_LABELS = {
    r"^.+\s+on\s+": "[aihe] on...",
    r"^yksi\s+": "Yksi...",
    r"^lisäksi\s+": "Lisäksi...",
    r"^toisaalta\s+": "Toisaalta...",
    r"^tämä\s+": "Tämä...",
    r"^näin\s+": "Näin...",
    r"^historia\s+on\s+": "Historia on...",
    r"^historiaa\s+": "Historiaa...",
    r"^yhteenvetona\s+": "Yhteenvetona...",
    r"^lopuksi\s+": "Lopuksi...",
    r"^on\s+tärkeää\s+": "On tärkeää...",
    r"^voidaan\s+": "Voidaan...",
    r"^teksti\s+": "Teksti...",
    r"^teoksessa\s+": "Teoksessa...",
    r"^novellissa\s+": "Novellissa...",
    r"^kirjassa\s+": "Kirjassa...",
}


def normalize_opening_signature(sentence):
    words = split_words(sentence)
    if not words:
        return ""

    first = words[0]
    second = words[1] if len(words) > 1 else ""
    third = words[2] if len(words) > 2 else ""

    if second in {"on", "ovat", "oli", "olivat"}:
        return "[aihe] olla"

    if first in {"yksi", "lisäksi", "toisaalta", "yhteenvetona", "lopuksi", "tämä", "näin"}:
        return first

    if first in {"historia", "historiaa", "teksti", "teoksessa", "novellissa", "kirjassa"}:
        return first

    if first == "on" and second == "tärkeää":
        return "on tärkeää"

    if first == "voidaan":
        return "voidaan"

    return f"{first} {second} {third}".strip()


def opening_sentence_analysis(text):
    paragraphs = split_paragraphs(text)

    if not paragraphs:
        return {
            "score": 0,
            "ratio": 0,
            "repetition": 0,
            "count": 0,
            "generic_count": 0,
            "examples": [],
            "patterns": [],
            "teacher_questions": []
        }

    first_sentences = []
    for p in paragraphs:
        sents = split_sentences(p)
        if sents:
            first_sentences.append(sents[0].strip())

    if not first_sentences:
        return {
            "score": 0,
            "ratio": 0,
            "repetition": 0,
            "count": 0,
            "generic_count": 0,
            "examples": [],
            "patterns": [],
            "teacher_questions": []
        }

    generic_count = 0
    matched_labels = []
    examples = []

    for s in first_sentences:
        s_low = s.lower().strip()
        matched = False

        for pattern in GENERIC_OPENING_PATTERNS:
            if re.search(pattern, s_low):
                generic_count += 1
                matched_labels.append(GENERIC_OPENING_LABELS.get(pattern, pattern))
                examples.append(s)
                matched = True
                break

        if not matched:
            sig = normalize_opening_signature(s_low)
            matched_labels.append(sig)

    ratio = generic_count / len(first_sentences)

    signature_counts = Counter(matched_labels)
    repetition = max(signature_counts.values()) / len(first_sentences) if matched_labels else 0

    score = (
        min(10, ratio * 12) * 0.65
        + min(10, repetition * 10) * 0.35
    )

    common_patterns = [
        {"pattern": pattern, "count": count}
        for pattern, count in signature_counts.most_common(5)
    ]

    teacher_questions = []

    if score >= 5:
        teacher_questions.extend([
            "Useat kappaleet alkavat samalla tavalla. Kirjoita yksi kappale uudelleen eri aloituksella.",
            "Miksi valitsit juuri nämä kappalealoitukset?",
            "Voitko aloittaa yhden kappaleen suoraan konkreettisella esimerkillä?"
        ])

    return {
        "score": round(score, 1),
        "ratio": round(ratio, 2),
        "repetition": round(repetition, 2),
        "count": len(first_sentences),
        "generic_count": generic_count,
        "examples": examples[:5],
        "patterns": common_patterns,
        "teacher_questions": teacher_questions
    }


# =========================
# FLAGS
# =========================

def make_flags(components):
    flags = []

    if components["syntax_clean"] >= 9:
        flags.append({
            "level": "high",
            "title": "Erittäin korkea syntaksinen puhtaus",
            "text": "Tekstin virkkeet ovat poikkeuksellisen siistejä ja viimeisteltyjä."
        })
    elif components["syntax_clean"] >= 8:
        flags.append({
            "level": "mid",
            "title": "Koholla oleva syntaksinen puhtaus",
            "text": "Teksti on syntaktisesti hyvin hallittua."
        })

    if components["syntax_human"] <= 2.5:
        flags.append({
            "level": "high",
            "title": "Matala inhimillinen vaihtelu",
            "text": "Tekstissä on vähän rikkinäisyyttä, vaihtelua tai luonnollista epätasaisuutta."
        })
    elif components["syntax_human"] <= 4:
        flags.append({
            "level": "mid",
            "title": "Vähäinen inhimillinen vaihtelu",
            "text": "Tekstissä on melko vähän luonnollista vaihtelua."
        })

    if components["syntax_imbalance_final"] >= 7:
        flags.append({
            "level": "high",
            "title": "Erittäin vahva rakenteellinen epätasapaino",
            "text": "Teksti on erittäin virheetöntä, mutta sisältää hyvin vähän luonnollista vaihtelua. Tämä voi viitata vahvasti kontrolloituun tuotantoprosessiin."
        })
    elif components["syntax_imbalance_final"] >= 5:
        flags.append({
            "level": "high",
            "title": "Rakenteellinen epätasapaino",
            "text": "Teksti on hyvin virheetöntä, mutta luonnollinen vaihtelu jää vähäiseksi. Tämä on yksi tärkeimmistä tarkennettavista signaaleista."
        })
    elif components["syntax_imbalance_final"] >= 3:
        flags.append({
            "level": "mid",
            "title": "Lievä rakenteellinen epätasapaino",
            "text": "Tekstin puhtaus on jonkin verran korkeampi kuin sen luonnollinen vaihtelu."
        })

    if components["syntax_ai"] >= 8.5:
        flags.append({
            "level": "high",
            "title": "Korkea syntaksinen AI-tyylisyys",
            "text": "Syntaktinen kokonaisprofiili muistuttaa vahvasti kontrolloitua AI-tyylistä tekstiä."
        })
    elif components["syntax_ai"] >= 7:
        flags.append({
            "level": "mid",
            "title": "Koholla oleva syntaksinen AI-tyylisyys",
            "text": "Tekstin syntaktinen profiili on tavallista kontrolloidumpi."
        })

    if components["concept_surface"] >= 7:
        flags.append({
            "level": "high",
            "title": "Korkea käsitteellinen pintataso",
            "text": "Tekstissä voi olla käsitteitä, joiden ymmärtäminen kannattaa tarkistaa."
        })
    elif components["concept_surface"] >= 5:
        flags.append({
            "level": "mid",
            "title": "Koholla oleva käsitteellinen pintataso",
            "text": "Tekstissä on jonkin verran tarkistettavaa käsitteellistä kieltä."
        })

    if components.get("opening_generic", 0) >= 7:
        flags.append({
            "level": "high",
            "title": "Kaavamaiset kappalealoitukset",
            "text": "Useat kappaleet alkavat samalla tai hyvin samankaltaisella rakenteella."
        })
    elif components.get("opening_generic", 0) >= 5:
        flags.append({
            "level": "mid",
            "title": "Melko kaavamaiset kappalealoitukset",
            "text": "Kappaleiden aloituksissa on jonkin verran toistuvaa rakennetta."
        })

    if components["experience_used_in_score"]:
        if components["experience_gap"] >= 8:
            flags.append({
                "level": "high",
                "title": "Kokemuksellisuus jää ohueksi",
                "text": "Tekstissä on vähän tarkkoja omia havaintoja tai tilanteita."
            })
        elif components["experience_gap"] >= 6:
            flags.append({
                "level": "mid",
                "title": "Kokemuksellisuus on melko ohutta",
                "text": "Tekstissä voisi olla enemmän konkreettisia tilanteita."
            })

    return flags


# =========================
# LEVEL LOGIC
# =========================

def get_level(score):
    if score < 6:
        return "Ihmismäinen / luonnollinen vaihtelu"
    if score < 8:
        return "Rakenteellisesti kontrolloitu"
    return "Todennäköisesti AI-tyylinen"


def get_interpretation(score, concept_score, experience_score, text_type, opening_score=0, imbalance=None):
    opening_note = ""

    if opening_score >= 7:
        opening_note = " Kappalealoitukset ovat lisäksi kaavamaisia, joten tekstin syntyprosessia kannattaa tarkentaa."
    elif opening_score >= 5:
        opening_note = " Kappalealoituksissa on jonkin verran toisteisuutta."

    imbalance_note = ""
    if imbalance:
        if imbalance["final"] >= 7:
            imbalance_note = " Keskeisin signaali on erittäin vahva epätasapaino: teksti on hyvin puhdasta, mutta luonnollinen vaihtelu on matalaa."
        elif imbalance["final"] >= 5:
            imbalance_note = " Keskeinen signaali on rakenteellinen epätasapaino: tekstin puhtaus on selvästi korkeampi kuin luonnollinen vaihtelu."
        elif imbalance["final"] >= 3:
            imbalance_note = " Tekstissä näkyy lievää rakenteellista epätasapainoa."

    if text_type["type"] == "academic":
        if score >= 8 and concept_score >= 6:
            return "Teksti on reaaliaineen esseeksi hyvin kontrolloitua ja siinä on käsitteellistä pintatasoa. Opettajan kannattaa tarkistaa keskeisten käsitteiden ymmärtäminen." + imbalance_note + opening_note
        if score >= 8:
            return "Teksti on reaaliaineen esseeksi rakenteellisesti hyvin kontrolloitua. Kokemuksellisuutta ei painoteta, koska tässä tekstityypissä sitä ei yleensä kuulu olla." + imbalance_note + opening_note
        if score >= 6:
            return "Teksti on rakenteellisesti melko kontrolloitua. Reaaliaineen esseessä tämä voi olla normaalia, mutta käsitteiden ymmärtämistä ja tekstin syntyprosessia voi silti tarkistaa." + imbalance_note + opening_note
        return "Tekstissä näkyy luonnollista vaihtelua. Tulos ei viittaa erityisen vahvaan rakenteelliseen kontrolliin." + imbalance_note + opening_note

    if text_type["type"] == "personal":
        if score >= 8 and experience_score >= 6:
            return "Tekstissä yhdistyy vahva rakenteellinen kontrolli ja kokemuksellisuuden ohuus. Opettajan kannattaa kysyä kirjoittajalta konkreettisia tilanteita ja omaa havaintoa." + imbalance_note + opening_note
        if score >= 8:
            return "Teksti on rakenteellisesti hyvin kontrolloitua. Tämä ei todista tekoälyn käyttöä, mutta rakenne muistuttaa viimeisteltyä AI-tyylistä tekstiä." + imbalance_note + opening_note
        if score >= 6 and experience_score >= 6:
            return "Teksti on melko kontrolloitua ja henkilökohtaiset, tarkat tilanteet jäävät vähäisiksi. Opettajan kannattaa kysyä yhdestä konkreettisesta tapahtumasta." + imbalance_note + opening_note
        if score >= 6:
            return "Teksti on melko kontrolloitua. Tämä voi johtua hyvästä kirjoitustaidosta, muokkaamisesta, mallitekstistä tai AI-avusteisuudesta." + imbalance_note + opening_note
        return "Tekstissä näkyy luonnollista vaihtelua. Tulos ei viittaa erityisen vahvaan rakenteelliseen kontrolliin." + imbalance_note + opening_note

    if score >= 8:
        return "Teksti on rakenteellisesti hyvin kontrolloitua. Tämä ei todista tekoälyn käyttöä, mutta antaa syyn tarkistaa tekstin syntyprosessia tai keskeisiä sisältökohtia." + imbalance_note + opening_note
    if score >= 6:
        return "Teksti on melko kontrolloitua. Tulos kannattaa tulkita tekstilajin ja tehtävänannon mukaan." + imbalance_note + opening_note
    return "Tekstissä näkyy luonnollista vaihtelua." + imbalance_note + opening_note


# =========================
# MAIN ANALYSIS
# =========================

def analyze_text(text, metadata=None):
    words = split_words(text)
    sentences = split_sentences(text)

    if len(words) < 20:
        return {
            "score": 4.0,
            "level": "Liian lyhyt",
            "interpretation": "Teksti on liian lyhyt luotettavaan rakenteelliseen arvioon.",
            "metadata": metadata,
            "word_count": len(words),
            "sentence_count": len(sentences),
            "components": {},
            "flags": [],
            "teacher_questions": []
        }

    text_type = detect_text_type(text)

    lengths = [len(split_words(s)) for s in sentences]
    variance = statistics.pvariance(lengths) if lengths else 0
    structure = max(4, min(10, 10 - variance / 10))

    lexical = len(set(words)) / len(words)
    lexical_score = max(4, min(10, lexical * 12))

    syn = syntax_analysis(text)
    concept = concept_analysis(text)
    experience = experience_analysis(text)
    opening = opening_sentence_analysis(text)
    imbalance = imbalance_analysis(syn, len(words), opening["score"])

    if text_type["type"] == "personal":
        score = (
            structure * 0.08
            + lexical_score * 0.06
            + syn["ai"] * 0.54
            + concept["score"] * 0.09
            + experience["score"] * 0.12
            + opening["score"] * 0.03
            + imbalance["final"] * 0.08
        )

        if syn["ai"] >= 7 and experience["score"] >= 7:
            score += 0.4

    elif text_type["type"] == "academic":
        score = (
            structure * 0.10
            + lexical_score * 0.06
            + syn["ai"] * 0.54
            + concept["score"] * 0.14
            + opening["score"] * 0.05
            + imbalance["final"] * 0.11
        )

    else:
        score = (
            structure * 0.10
            + lexical_score * 0.07
            + syn["ai"] * 0.57
            + concept["score"] * 0.09
            + opening["score"] * 0.05
            + imbalance["final"] * 0.12
        )

    if syn["ai"] >= 7 and syn["human"] <= 3 and opening["score"] >= 6:
        score += 0.5

    if syn["clean"] >= 8 and syn["human"] <= 3 and imbalance["final"] >= 5:
        score += 0.4

    score = round(max(0, min(10, score)), 1)

    components = {
        "structure": round(structure, 1),
        "lexical": round(lexical_score, 1),
        "syntax_ai": syn["ai"],
        "syntax_clean": syn["clean"],
        "syntax_human": syn["human"],
        "syntax_imbalance_raw": imbalance["raw"],
        "syntax_imbalance_adjusted": imbalance["adjusted"],
        "syntax_imbalance_final": imbalance["final"],
        "syntax_imbalance_level": imbalance["level"],
        "concept_surface": concept["score"],
        "experience_gap": experience["score"],
        "opening_generic": opening["score"],
        "experience_used_in_score": text_type["experience_weighted"]
    }

    flags = make_flags(components)

    teacher_questions = []

    if text_type["type"] == "personal":
        teacher_questions.extend(experience.get("teacher_questions", []))

    teacher_questions.extend(concept.get("teacher_questions", []))
    teacher_questions.extend(opening.get("teacher_questions", []))

    if text_type["type"] == "academic":
        teacher_questions.extend([
            "Selitä esseen keskeisin käsite omin sanoin.",
            "Mikä on tekstin tärkein väite, ja mihin historialliseen esimerkkiin se perustuu?",
            "Mitä eroa on tekstissä mainituilla ideologioilla tai johtamistavoilla?",
            "Mikä kohta tekstistä vaatisi lähteen tai tarkemman perustelun?"
        ])

    return {
        "score": score,
        "level": get_level(score),
        "interpretation": get_interpretation(
            score,
            concept["score"],
            experience["score"],
            text_type,
            opening["score"],
            imbalance
        ),
        "text_type": text_type,
        "components": components,
        "flags": flags,
        "syntax": syn,
        "imbalance": imbalance,
        "concepts": concept,
        "experience": experience,
        "opening": opening,
        "teacher_questions": teacher_questions[:8],
        "word_count": len(words),
        "sentence_count": len(sentences),
        "metadata": metadata
    }


# =========================
# BATCH + PDF HELPERS
# =========================

async def analyze_uploaded_file(file: UploadFile):
    data = await file.read()
    content = extract_text_from_bytes(file.filename, data)

    metadata = None
    if file.filename.lower().endswith(".docx"):
        metadata = read_docx_metadata(data)

    analysis = analyze_text(content, metadata)
    analysis["filename"] = file.filename

    return analysis


def summarize_batch(results):
    scores = [r["score"] for r in results if isinstance(r.get("score"), (int, float))]

    if not scores:
        return {
            "count": 0,
            "mean": 0,
            "median": 0,
            "std": 0,
            "min": 0,
            "max": 0,
            "over_7": 0,
            "over_8": 0,
        }

    return {
        "count": len(scores),
        "mean": round(statistics.mean(scores), 2),
        "median": round(statistics.median(scores), 2),
        "std": round(statistics.stdev(scores), 2) if len(scores) > 1 else 0,
        "min": min(scores),
        "max": max(scores),
        "over_7": sum(1 for s in scores if s >= 7),
        "over_8": sum(1 for s in scores if s >= 8),
    }


def compact_batch_result(r):
    c = r.get("components", {})

    return {
        "filename": r.get("filename"),
        "score": r.get("score"),
        "level": r.get("level"),
        "word_count": r.get("word_count"),
        "sentence_count": r.get("sentence_count"),
        "text_type": r.get("text_type", {}).get("label"),
        "main_signal": c.get("syntax_imbalance_level", "-"),
        "syntax_clean": c.get("syntax_clean"),
        "syntax_human": c.get("syntax_human"),
        "syntax_ai": c.get("syntax_ai"),
        "syntax_imbalance_final": c.get("syntax_imbalance_final"),
        "concept_surface": c.get("concept_surface"),
        "opening_generic": c.get("opening_generic"),
        "experience_gap": c.get("experience_gap"),
        "full": r,
    }


def pdf_safe(text):
    if text is None:
        return "-"
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def make_batch_pdf(results, summary):
    if colors is None:
        raise HTTPException(
            status_code=500,
            detail="ReportLab puuttuu. Asenna: pip install reportlab"
        )

    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
    )

    styles = getSampleStyleSheet()
    story = []

    title = styles["Title"]
    h2 = styles["Heading2"]
    h3 = styles["Heading3"]
    normal = styles["BodyText"]

    story.append(Paragraph("Textinator V5.2 - koontiraportti", title))
    story.append(Spacer(1, 12))

    disclaimer = (
        "Raportti ei osoita tekoälyn käyttöä, vilppiä tai tekijyyttä. "
        "Tulokset kuvaavat tekstien rakenteellista kontrollia, luonnollista vaihtelua "
        "ja opettajan tarkistettavaksi sopivia signaaleja. Lopullinen tulkinta kuuluu aina opettajalle."
    )

    story.append(Paragraph(disclaimer, normal))
    story.append(Spacer(1, 16))

    story.append(Paragraph("1. Kokonaisarvio", h2))

    summary_data = [
        ["Analysoituja tekstejä", summary["count"]],
        ["Keskiarvo", f'{summary["mean"]} / 10'],
        ["Mediaani", f'{summary["median"]} / 10'],
        ["Hajonta", summary["std"]],
        ["Matalin", summary["min"]],
        ["Korkein", summary["max"]],
        ["Tekstejä >= 7.0", summary["over_7"]],
        ["Tekstejä >= 8.0", summary["over_8"]],
    ]

    summary_table = Table(summary_data, colWidths=[7 * cm, 5 * cm])
    summary_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))

    story.append(summary_table)
    story.append(Spacer(1, 16))

    story.append(Paragraph("2. Kaikkien tekstien taulukko", h2))

    table_data = [["Tiedosto", "Score", "Taso", "Sanat", "Pääsignaali"]]

    for r in results:
        c = r.get("components", {})
        table_data.append([
            pdf_safe(r.get("filename", "-")[:32]),
            pdf_safe(r.get("score", "-")),
            pdf_safe(r.get("level", "-")[:28]),
            pdf_safe(r.get("word_count", "-")),
            pdf_safe(c.get("syntax_imbalance_level", "-")),
        ])

    result_table = Table(
        table_data,
        colWidths=[5.2 * cm, 1.5 * cm, 4.5 * cm, 1.5 * cm, 3.2 * cm],
        repeatRows=1
    )

    result_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef3ff")),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.lightgrey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))

    story.append(result_table)
    story.append(PageBreak())

    story.append(Paragraph("3. Yksittäisten tekstien analyysit", h2))
    story.append(Spacer(1, 8))

    for idx, r in enumerate(results, start=1):
        c = r.get("components", {})
        text_type = r.get("text_type", {})
        questions = r.get("teacher_questions", [])

        story.append(Paragraph(f"{idx}. {pdf_safe(r.get('filename', '-'))}", h3))
        story.append(Paragraph(f"Score: <b>{pdf_safe(r.get('score', '-'))} / 10</b>", normal))
        story.append(Paragraph(f"Taso: {pdf_safe(r.get('level', '-'))}", normal))
        story.append(Paragraph(f"Tekstityyppi: {pdf_safe(text_type.get('label', '-'))}", normal))
        story.append(Paragraph(
            f"Sanamäärä: {pdf_safe(r.get('word_count', '-'))} | "
            f"Virkemäärä: {pdf_safe(r.get('sentence_count', '-'))}",
            normal
        ))
        story.append(Spacer(1, 6))

        component_data = [
            ["Osatekijä", "Arvo"],
            ["Syntaksinen puhtaus", c.get("syntax_clean", "-")],
            ["Inhimillinen vaihtelu", c.get("syntax_human", "-")],
            ["Syntaksinen AI-tyylisyys", c.get("syntax_ai", "-")],
            ["Rakenteellinen epätasapaino", c.get("syntax_imbalance_final", "-")],
            ["Käsitteellinen pintataso", c.get("concept_surface", "-")],
            ["Kappalealoitusten kaavamaisuus", c.get("opening_generic", "-")],
        ]

        component_table = Table(component_data, colWidths=[8 * cm, 3 * cm])
        component_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.lightgrey),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))

        story.append(component_table)
        story.append(Spacer(1, 8))

        story.append(Paragraph("<b>Tulkinta:</b>", normal))
        story.append(Paragraph(pdf_safe(r.get("interpretation", "-")), normal))
        story.append(Spacer(1, 6))

        if questions:
            story.append(Paragraph("<b>Opettajan tarkistuskysymykset:</b>", normal))
            for q in questions[:5]:
                story.append(Paragraph(f"- {pdf_safe(q)}", normal))

        story.append(Spacer(1, 16))

    doc.build(story)

    buffer.seek(0)
    return buffer


# =========================
# API
# =========================

@app.get("/api/status")
async def status():
    return {"status": "Textinator backend running", "version": "V5.2-batch"}


@app.post("/analyze")
async def analyze(
    file: UploadFile = File(None),
    text: str = Form(None),
    x_access_password: str = Header(None),
):
    if x_access_password != ACCESS_PASSWORD:
        raise HTTPException(status_code=401, detail="Väärä salasana")

    metadata = None

    if file:
        data = await file.read()
        content = extract_text_from_bytes(file.filename, data)

        if file.filename.lower().endswith(".docx"):
            metadata = read_docx_metadata(data)

    elif text:
        content = text
    else:
        raise HTTPException(status_code=400, detail="Ei syötettä")

    return analyze_text(content, metadata)


@app.post("/batch")
async def batch_analyze(
    files: list[UploadFile] = File(...),
    x_access_password: str = Header(None),
):
    if x_access_password != ACCESS_PASSWORD:
        raise HTTPException(status_code=401, detail="Väärä salasana")

    if not files:
        raise HTTPException(status_code=400, detail="Ei tiedostoja")

    full_results = []

    for file in files:
        analysis = await analyze_uploaded_file(file)
        full_results.append(analysis)

    summary = summarize_batch(full_results)
    compact_results = [compact_batch_result(r) for r in full_results]

    return {
        "summary": summary,
        "results": compact_results
    }


@app.post("/batch/report/pdf")
async def batch_report_pdf(
    files: list[UploadFile] = File(...),
    x_access_password: str = Header(None),
):
    if x_access_password != ACCESS_PASSWORD:
        raise HTTPException(status_code=401, detail="Väärä salasana")

    if not files:
        raise HTTPException(status_code=400, detail="Ei tiedostoja")

    full_results = []

    for file in files:
        analysis = await analyze_uploaded_file(file)
        full_results.append(analysis)

    summary = summarize_batch(full_results)
    pdf_buffer = make_batch_pdf(full_results, summary)

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": "attachment; filename=Textinator_koontiraportti.pdf"
        }
    )


# =========================
# FRONTEND STATIC SERVING
# =========================

FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "frontend_dist")

if os.path.exists(FRONTEND_DIR):
    assets_dir = os.path.join(FRONTEND_DIR, "assets")

    if os.path.exists(assets_dir):
        app.mount(
            "/assets",
            StaticFiles(directory=assets_dir),
            name="assets",
        )

    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        index_path = os.path.join(FRONTEND_DIR, "index.html")
        return FileResponse(index_path)