"""Compréhension locale des demandes en français (sans IA, sans réseau).

Le module ne touche jamais au disque : il transforme une phrase en intention. Une demande qui
contient une précision non prise en charge est refusée plutôt qu'exécutée à moitié.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

DAYS = ("dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi")

FILE_TYPES: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    r"pdfs?": ("PDF", (".pdf",)),
    r"images?|photos?|captures?(?: d.ecran)?": (
        "images",
        (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"),
    ),
    r"videos?|films?": ("vidéos", (".mp4", ".avi", ".mkv", ".mov", ".webm")),
    r"musiques?|audios?|mp3|chansons?": ("musiques", (".mp3", ".wav", ".flac", ".aac", ".ogg")),
    r"excels?|tableurs?|classeurs?": ("classeurs Excel", (".xls", ".xlsx", ".csv")),
    r"words?": ("documents Word", (".doc", ".docx")),
    r"archives?|zips?": ("archives", (".zip", ".rar", ".7z", ".tar", ".gz")),
}

FOLDER_WORDS: Dict[str, str] = {
    r"telechargements?|downloads?": "downloads",
    r"bureau|desktop": "desktop",
    r"(?:mes|dossier|dans|dossier des|dossier mes) documents": "documents",
    r"(?:dossier|dans) (?:mes )?images": "pictures",
}

# Précisions que le moteur local ne sait pas appliquer : mieux vaut le dire que les ignorer.
UNSUPPORTED_DETAILS = (
    r"\b(?:sauf|excepte|hormis|sans|a part)\b",
    r"\b(?:plus|moins) (?:de|que|vieux|ancien|grand|gros|petit)",
    r"\b(?:anciens?|anciennes?|vieux|vieilles?|recents?|recentes?|derniers?|dernieres?|hier|aujourd.hui)\b",
    r"\b(?:contenant|contiennent|nommes?|appeles?|commencent?|commencant|finissent)\b",
    r"\b(?:avant|apres|depuis)\b",
)


@dataclass
class ParsedRequest:
    intent: str  # sort | scan | undo | automate | unsupported | unknown
    folder_key: Optional[str] = None
    folder_path: Optional[str] = None
    extensions: List[str] = field(default_factory=list)
    type_label: str = ""
    trigger: Optional[str] = None  # cron | watch
    cron: Optional[str] = None
    when_label: str = ""
    message: str = ""


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower().replace("’", "'"))
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", plain).strip()


def _find_folder(text: str) -> Tuple[Optional[str], str]:
    for pattern, key in FOLDER_WORDS.items():
        match = re.search(rf"\b(?:{pattern})\b", text)
        if match:
            return key, f"{text[: match.start()]} {text[match.end():]}"
    return None, text


def _find_types(text: str) -> Tuple[List[str], str]:
    extensions: List[str] = []
    labels: List[str] = []
    for pattern, (label, exts) in FILE_TYPES.items():
        if re.search(rf"\b(?:{pattern})\b", text):
            labels.append(label)
            extensions.extend(ext for ext in exts if ext not in extensions)
    for raw in re.findall(r"(?<![\w.])\.([a-z0-9]{1,8})\b", text):
        ext = f".{raw}"
        if ext not in extensions:
            extensions.append(ext)
            labels.append(ext)
    return extensions, " et ".join(labels)


def _find_time(text: str) -> Optional[Tuple[int, int]]:
    match = re.search(r"\b(\d{1,2})\s*(?:h|heures?|:)\s*(\d{2})?\b", text)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2) or 0)
        return (hour, minute) if hour < 24 and minute < 60 else None
    for word, hour in (("minuit", 0), ("matin", 9), ("midi", 12), ("soir", 18)):
        if re.search(rf"\b{word}s?\b", text):
            return hour, 0
    return 9, 0


def _find_schedule(text: str) -> Tuple[Optional[str], str, bool]:
    """Retourne (cron, libellé, reconnu mais heure invalide)."""
    if re.search(r"\b(?:chaque|toutes les) heures?\b", text):
        return "0 * * * *", "toutes les heures", False
    recurring = re.search(r"\b(?:chaque|tous les|toutes les)\b", text)
    if not recurring:
        return None, "", False
    days = [i for i, day in enumerate(DAYS) if re.search(rf"\b{day}s?\b", text)]
    when: Optional[str] = None
    label = ""
    if days:
        when = f"* * {','.join(str(d) for d in days)}"
        label = "chaque " + " et ".join(DAYS[d] for d in days)
    elif re.search(r"\b(?:chaque|tous les) (?:jours?|matins?|soirs?|midis?)\b", text):
        when, label = "* * *", "chaque jour"
    elif re.search(r"\b(?:chaque|toutes les) semaines?\b", text):
        when, label = "* * 1", "chaque lundi"
    elif re.search(r"\b(?:chaque|tous les) mois\b", text):
        when, label = "1 * *", "le 1er de chaque mois"
    if when is None:
        return None, "", False
    time = _find_time(text)
    if time is None:
        return None, "", True
    hour, minute = time
    return f"{minute} {hour} {when}", f"{label} à {hour} h {minute:02d}", False


def parse_request(text: str) -> ParsedRequest:
    plain = normalize(text)
    path_match = re.search(r"[A-Za-z]:\\[^\"«»<>|?*\n]*", text)
    folder_path = path_match.group(0).strip().rstrip(".,;") if path_match else None
    if folder_path:
        plain = normalize(text.replace(path_match.group(0), " "))

    if re.search(r"\b(?:supprim\w*|efface\w*|detrui\w*|vide[rsz]?|corbeille)\b", plain):
        return ParsedRequest(
            "unsupported",
            message="NEMESIS ne supprime jamais de fichier. Il peut en revanche les ranger ou isoler les doublons.",
        )
    if re.search(r"\b(?:e-?mails?|mails?|gmail|messages?|whatsapp|sms)\b", plain):
        return ParsedRequest(
            "unsupported", message="Les messages et Gmail ne sont pas encore branchés. Aujourd'hui, NEMESIS gère tes fichiers."
        )
    if re.search(r"\b(?:ouvre\w*|lance\w*|demarre\w*|eteins|eteindre|redemarre\w*|clique\w*|installe\w*)\b", plain):
        return ParsedRequest(
            "unsupported", message="Le contrôle des programmes n'est pas encore disponible. Aujourd'hui, NEMESIS gère tes fichiers."
        )
    if re.search(r"\b(?:ne|n')\s*\S+.*\b(?:pas|plus|jamais|rien)\b", plain):
        return ParsedRequest(
            "unsupported", message="Je ne suis pas sûr de comprendre une demande négative. Dis-moi plutôt ce que je dois faire."
        )

    undo = re.search(r"\b(?:annul\w*|defai\w*|restaur\w*|retabli\w*)\b|\bremet\w* (?:tout |les fichiers )?(?:en|a leur) place\b", plain)
    sort = re.search(r"\b(?:rang(?:e|es|er|ez)|tri|trie\w*|class(?:e|es|er|ez)|organis\w*|ordonne\w*|doublons?)\b", plain)
    scan = re.search(r"\b(?:analys\w*|scann?\w*|regard\w*|montr\w*|list\w*|combien|contenu|contient|inspect\w*)\b", plain)

    cron, when_label, bad_time = _find_schedule(plain)
    watch = bool(
        re.search(r"\b(?:des qu|quand|lorsqu|automatiquement|a chaque|chaque (?:nouveau|nouvelle|fois))", plain)
    ) and cron is None
    # « montre » ou « analyse » + un rythme n'aurait aucun effet visible : seul le rangement s'automatise.
    recurring = cron is not None or watch or bad_time

    if undo and not sort and not recurring:
        return ParsedRequest("undo")
    if not sort and not scan:
        if re.search(r"\b(?:deplac\w*|mets|mettre|renomm\w*|copi\w*|envoi\w*)\b", plain):
            return ParsedRequest(
                "unsupported",
                message="Pour déplacer ou renommer un fichier précis, choisis-le dans la page Fichiers. Ici, je sais ranger un dossier entier.",
            )
        return ParsedRequest("unknown")

    for pattern in UNSUPPORTED_DETAILS:
        found = re.search(pattern, plain)
        if found:
            return ParsedRequest(
                "unsupported",
                message=(
                    f"Je ne sais pas encore appliquer « {found.group(0)} ». Je préfère ne rien préparer plutôt que "
                    "d'ignorer cette précision. Tu peux filtrer par type de fichier (PDF, images…) ou créer une règle détaillée."
                ),
            )

    folder_key, rest = _find_folder(plain)
    extensions, type_label = _find_types(rest)
    parsed = ParsedRequest(
        "sort" if sort else "scan",
        folder_key=None if folder_path else folder_key,
        folder_path=folder_path,
        extensions=extensions,
        type_label=type_label,
    )
    if recurring:
        if not sort:
            return ParsedRequest("unsupported", message="Pour l'instant, seul le rangement peut être automatisé.")
        if bad_time:
            return ParsedRequest("unsupported", message="Je n'ai pas compris l'heure. Exemple : « chaque vendredi à 18 h ».")
        parsed.intent = "automate"
        parsed.trigger = "cron" if cron else "watch"
        parsed.cron = cron
        parsed.when_label = when_label or "dès qu'un fichier arrive"
    return parsed
