"""Initial placement item bank, English and German, A1 to C1 (§19, DEC-027, DEC-070).

Five items per level (one block), mixing vocabulary, grammar, reading, listening (read by the
browser's speech synthesis) and situations. Written by the CTO: **to be validated by a
language teacher** before production. Versioned with the code so that every change is
reviewed; a session records the keys of the items it served."""

from dataclasses import dataclass
from typing import Any

BANK_VERSION = "2026-12-19"


@dataclass(frozen=True)
class PlacementItem:
    key: str
    language: str
    level: str
    skill: str
    type: str
    prompt: dict[str, Any]
    answer_key: dict[str, Any]


def _mcq(
    key: str, skill: str, question: str, options: list[str], correct: int
) -> tuple[str, str, str, dict[str, Any], dict[str, Any]]:
    return key, skill, "mcq", {"question": question, "options": options}, {"correct_index": correct}


def _listen(
    key: str, audio: str, question: str, options: list[str], correct: int
) -> tuple[str, str, str, dict[str, Any], dict[str, Any]]:
    return (
        key,
        "listening",
        "listening_mcq",
        {"audio_text": audio, "question": question, "options": options},
        {"correct_index": correct},
    )


def _fill(
    key: str, skill: str, text: str, answers: list[list[str]], hint: str | None = None
) -> tuple[str, str, str, dict[str, Any], dict[str, Any]]:
    prompt: dict[str, Any] = {"text": text}
    if hint:
        prompt["hint"] = hint
    return key, skill, "fill_blank", prompt, {"answers": answers}


def _order(
    key: str, items: list[str], order: list[int]
) -> tuple[str, str, str, dict[str, Any], dict[str, Any]]:
    return key, "grammar", "ordering", {"items": items}, {"order": order}


_RAW: dict[tuple[str, str], list[tuple[str, str, str, dict[str, Any], dict[str, Any]]]] = {
    # --- English ---------------------------------------------------------------------------
    ("en", "A1"): [
        _mcq(
            "en-a1-1",
            "vocabulary",
            "Choisissez le mot qui veut dire « pomme ».",
            ["apple", "pear", "bread"],
            0,
        ),
        _mcq("en-a1-2", "grammar", "Complétez : She ___ a student.", ["am", "is", "are"], 1),
        _fill("en-a1-3", "grammar", "I ___ two brothers.", [["have"]], "(have / has)"),
        _listen(
            "en-a1-4",
            "Hello, my name is Sara. I am ten years old.",
            "Quel âge a Sara ?",
            ["8 ans", "10 ans", "12 ans"],
            1,
        ),
        _mcq(
            "en-a1-5",
            "reading",
            "On vous dit « Good morning! ». Que répondez-vous ?",
            ["Good night!", "Good morning!", "Goodbye!"],
            1,
        ),
    ],
    ("en", "A2"): [
        _mcq(
            "en-a2-1",
            "grammar",
            "Complétez : Yesterday I ___ to the cinema.",
            ["go", "went", "gone"],
            1,
        ),
        _mcq(
            "en-a2-2",
            "vocabulary",
            "Quel mot désigne la personne qui soigne les malades à l'hôpital ?",
            ["a nurse", "a waiter", "a farmer"],
            0,
        ),
        _order("en-a2-3", ["Do", "you", "like", "coffee"], [0, 1, 2, 3]),
        _listen(
            "en-a2-4",
            "The train to London leaves at half past nine from platform two.",
            "À quelle heure part le train ?",
            ["9 h 00", "9 h 30", "2 h 30"],
            1,
        ),
        _mcq(
            "en-a2-5",
            "reading",
            "Au restaurant, pour commander poliment, vous dites :",
            ["I want water.", "Could I have some water, please?", "Give me water."],
            1,
        ),
    ],
    ("en", "B1"): [
        _mcq(
            "en-b1-1",
            "grammar",
            "Complétez : I ___ in Algiers since 2020.",
            ["live", "have lived", "am living"],
            1,
        ),
        _mcq(
            "en-b1-2",
            "grammar",
            "Complétez : If it rains tomorrow, we ___ at home.",
            ["stay", "will stay", "would stay"],
            1,
        ),
        _mcq(
            "en-b1-3",
            "vocabulary",
            "« To look forward to something » signifie :",
            ["avoir hâte de quelque chose", "chercher quelque chose", "regarder derrière soi"],
            0,
        ),
        _listen(
            "en-b1-4",
            "I'm sorry, I can't come to the meeting on Friday because my flight has been cancelled, so I'll call you on Monday instead.",
            "Pourquoi la personne ne vient-elle pas ?",
            ["Elle est malade.", "Son vol a été annulé.", "Elle a une autre réunion."],
            1,
        ),
        _mcq(
            "en-b1-5",
            "reading",
            "« The museum is closed on Mondays, except during school holidays. » Pendant les vacances scolaires, le lundi, le musée est :",
            ["fermé", "ouvert", "ouvert le matin seulement"],
            1,
        ),
    ],
    ("en", "B2"): [
        _mcq(
            "en-b2-1",
            "grammar",
            "Complétez : By the time we arrived, the film ___.",
            ["already started", "had already started", "has already started"],
            1,
        ),
        _mcq(
            "en-b2-2",
            "grammar",
            "Complétez : If I ___ you, I would accept the offer.",
            ["am", "was", "were"],
            2,
        ),
        _mcq(
            "en-b2-3",
            "vocabulary",
            "« The project fell through » signifie que le projet :",
            ["a réussi", "a échoué", "a été retardé"],
            1,
        ),
        _mcq(
            "en-b2-4",
            "grammar",
            "Choisissez la phrase correcte :",
            ["She suggested to go out.", "She suggested going out.", "She suggested go out."],
            1,
        ),
        _listen(
            "en-b2-5",
            "Although the company's profits rose last year, the board decided to postpone any new investment until the market becomes more stable.",
            "Qu'a décidé le conseil ?",
            ["Investir tout de suite", "Reporter les investissements", "Vendre l'entreprise"],
            1,
        ),
    ],
    ("en", "C1"): [
        _mcq(
            "en-c1-1",
            "grammar",
            "Complétez : Not only ___ the deadline, but he also exceeded expectations.",
            ["he met", "did he meet", "he did meet"],
            1,
        ),
        _mcq(
            "en-c1-2",
            "vocabulary",
            "« To be at loggerheads with someone » signifie :",
            [
                "être en désaccord profond avec quelqu'un",
                "travailler en équipe",
                "être très fatigué",
            ],
            0,
        ),
        _mcq(
            "en-c1-3",
            "grammar",
            "Complétez : Had I known about the strike, I ___ the train.",
            ["wouldn't take", "wouldn't have taken", "didn't take"],
            1,
        ),
        _mcq(
            "en-c1-4",
            "vocabulary",
            "Le mot le plus proche de « ubiquitous » :",
            ["rare", "omnipresent", "ambiguous"],
            1,
        ),
        _mcq(
            "en-c1-5",
            "reading",
            "« His remarks, while ostensibly supportive, did little to dispel the doubts. » Les remarques :",
            [
                "ont dissipé les doutes",
                "semblaient favorables mais n'ont pas levé les doutes",
                "étaient ouvertement hostiles",
            ],
            1,
        ),
    ],
    # --- German ----------------------------------------------------------------------------
    ("de", "A1"): [
        _mcq(
            "de-a1-1",
            "vocabulary",
            "Choisissez le mot qui veut dire « pain ».",
            ["das Brot", "die Milch", "der Käse"],
            0,
        ),
        _mcq("de-a1-2", "grammar", "Complétez : Ich ___ Sara.", ["bin", "heiße", "habe"], 1),
        _fill("de-a1-3", "grammar", "Wir ___ aus Algerien.", [["kommen"]], "(kommen)"),
        _listen(
            "de-a1-4",
            "Hallo, ich bin Tom. Ich wohne in Berlin.",
            "Où habite Tom ?",
            ["à Munich", "à Berlin", "à Hambourg"],
            1,
        ),
        _mcq(
            "de-a1-5",
            "reading",
            "Pour dire « merci beaucoup », on dit :",
            ["Bitte schön", "Danke schön", "Guten Tag"],
            1,
        ),
    ],
    ("de", "A2"): [
        _mcq(
            "de-a2-1",
            "grammar",
            "Complétez : Gestern ___ ich ins Kino gegangen.",
            ["habe", "bin", "war"],
            1,
        ),
        _mcq(
            "de-a2-2",
            "reading",
            "« Die Bäckerei öffnet um 7 Uhr und schließt um 18 Uhr. » À quelle heure ferme la boulangerie ?",
            ["à 7 h", "à 18 h", "à 8 h"],
            1,
        ),
        _order("de-a2-3", ["Morgen", "fahre", "ich", "nach", "Hause"], [0, 1, 2, 3, 4]),
        _listen(
            "de-a2-4",
            "Der Zug nach München fährt um Viertel nach acht von Gleis drei.",
            "À quelle heure part le train ?",
            ["8 h 15", "7 h 45", "8 h 30"],
            0,
        ),
        _mcq(
            "de-a2-5",
            "vocabulary",
            "« Die Rechnung, bitte! » se dit :",
            ["pour commander à manger", "pour demander l'addition", "pour réserver une table"],
            1,
        ),
    ],
    ("de", "B1"): [
        _mcq(
            "de-b1-1",
            "grammar",
            "Complétez : Ich weiß nicht, ob er morgen ___.",
            ["kommt", "kommen", "kommst"],
            0,
        ),
        _mcq(
            "de-b1-2",
            "grammar",
            "Complétez : Das ist der Freund, ___ ich in Berlin getroffen habe.",
            ["der", "den", "dem"],
            1,
        ),
        _mcq(
            "de-b1-3",
            "vocabulary",
            "« sich auf etwas freuen » signifie :",
            [
                "avoir hâte de quelque chose",
                "s'énerver contre quelque chose",
                "se souvenir de quelque chose",
            ],
            0,
        ),
        _listen(
            "de-b1-4",
            "Leider kann ich am Freitag nicht kommen, weil mein Flug gestrichen wurde. Ich rufe dich am Montag an.",
            "Pourquoi la personne ne vient-elle pas ?",
            ["Elle est malade.", "Son vol a été annulé.", "Elle travaille."],
            1,
        ),
        _mcq(
            "de-b1-5",
            "reading",
            "« Das Museum ist montags geschlossen, außer in den Schulferien. » Pendant les vacances scolaires, le lundi, le musée est :",
            ["fermé", "ouvert", "ouvert le matin seulement"],
            1,
        ),
    ],
    ("de", "B2"): [
        _mcq(
            "de-b2-1",
            "grammar",
            "Complétez : Wenn ich mehr Zeit ___, würde ich reisen.",
            ["habe", "hätte", "hatte"],
            1,
        ),
        _mcq(
            "de-b2-2",
            "grammar",
            "Complétez : Das Haus ___ letztes Jahr renoviert.",
            ["wurde", "würde", "war geworden"],
            0,
        ),
        _mcq(
            "de-b2-3",
            "vocabulary",
            "« etwas in Kauf nehmen » signifie :",
            ["acheter quelque chose", "accepter un inconvénient", "refuser quelque chose"],
            1,
        ),
        _mcq(
            "de-b2-4",
            "grammar",
            "Choisissez la phrase correcte :",
            [
                "Trotz des Regens gingen wir spazieren.",
                "Trotz dem Regen wir gingen spazieren.",
                "Trotz der Regen gingen wir spazieren.",
            ],
            0,
        ),
        _listen(
            "de-b2-5",
            "Obwohl die Gewinne gestiegen sind, hat der Vorstand beschlossen, neue Investitionen zu verschieben, bis sich der Markt stabilisiert.",
            "Qu'a décidé le conseil ?",
            ["Investir tout de suite", "Reporter les investissements", "Vendre l'entreprise"],
            1,
        ),
    ],
    ("de", "C1"): [
        _mcq(
            "de-c1-1",
            "grammar",
            "Complétez : Er tat so, als ___ er nichts davon gewusst.",
            ["hat", "hätte", "habe"],
            1,
        ),
        _mcq(
            "de-c1-2",
            "vocabulary",
            "« jemandem einen Bären aufbinden » signifie :",
            ["raconter des bobards à quelqu'un", "aider quelqu'un", "menacer quelqu'un"],
            0,
        ),
        _mcq(
            "de-c1-3",
            "grammar",
            "Complétez : Die ___ Maßnahmen haben sich bewährt.",
            ["eingeführt", "eingeführten", "einführende"],
            1,
        ),
        _mcq(
            "de-c1-4",
            "vocabulary",
            "Le mot le plus proche de « unabdingbar » :",
            ["facultatif", "indispensable", "incompréhensible"],
            1,
        ),
        _mcq(
            "de-c1-5",
            "reading",
            "« Seine Äußerungen, wenngleich scheinbar wohlwollend, konnten die Zweifel kaum ausräumen. » Les remarques :",
            [
                "ont dissipé les doutes",
                "semblaient bienveillantes mais n'ont guère levé les doutes",
                "étaient ouvertement hostiles",
            ],
            1,
        ),
    ],
}

BANK: tuple[PlacementItem, ...] = tuple(
    PlacementItem(key, language, level, skill, kind, prompt, answer_key)
    for (language, level), items in _RAW.items()
    for key, skill, kind, prompt, answer_key in items
)
_BY_KEY = {item.key: item for item in BANK}


def items_for(language: str, level: str) -> list[PlacementItem]:
    return [item for item in BANK if item.language == language and item.level == level]


def item(key: str) -> PlacementItem | None:
    return _BY_KEY.get(key)


def languages() -> set[str]:
    return {item.language for item in BANK}
