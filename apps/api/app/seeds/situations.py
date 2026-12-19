"""The global library of communication situations (spec §15), reference data.

`ensure_situations` inserts the missing ones by slug and never overwrites a situation the
platform team has edited. Run on its own: `uv run python -m app.seeds.situations`.
Scenarios are written in English for the AI; the conversation is held in the learner's
target language. Keywords (English and German) feed the bridge P1 -> P2 (DEC-028)."""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7
from app.modules.communication.models import Situation, SituationCategory
from app.modules.content.models import ContentScope

D, T, W, G = (
    SituationCategory.DAILY_LIFE,
    SituationCategory.TRAVEL,
    SituationCategory.WORK,
    SituationCategory.GENERAL,
)

# slug, category, title_fr, objective_fr, scenario, min, max, keywords
SITUATIONS: list[tuple[str, SituationCategory, str, str, str, str, str, list[str]]] = [
    (
        "introduce-yourself",
        D,
        "Se présenter",
        "Dire comment tu t'appelles, d'où tu viens et ce que tu aimes.",
        "You meet the learner at a language club for the first time. Introduce yourself with a "
        "first name and ask them simple questions about themselves (name, where they come "
        "from, what they like). Goal: the learner introduces themselves in three facts.",
        "A1",
        "B1",
        [
            "name",
            "my name is",
            "i am",
            "come from",
            "heiße",
            "heißen",
            "wie heißt",
            "komme",
            "woher",
            "ich bin",
            "wie alt",
        ],
    ),
    (
        "talk-about-family",
        D,
        "Parler de sa famille",
        "Présenter les membres de ta famille et dire ce qu'ils font.",
        "You are a new friend curious about the learner's family. Ask about brothers, sisters, "
        "parents and what they like doing together. Goal: the learner describes two family "
        "members.",
        "A1",
        "B2",
        [
            "family",
            "brother",
            "sister",
            "has got",
            "have got",
            "familie",
            "bruder",
            "schwester",
            "haben",
        ],
    ),
    (
        "daily-habits",
        D,
        "Parler de ses habitudes",
        "Décrire ta routine : à quelle heure, quoi, avec qui.",
        "You compare daily routines with the learner. Ask what they usually do in the "
        "morning, after school or work, and at the weekend. Goal: the learner describes three "
        "habits with frequency words (always, usually, sometimes).",
        "A1",
        "B2",
        [
            "present simple",
            "every day",
            "usually",
            "always",
            "breakfast",
            "he / she / it",
            "-s",
            "does",
            "routine",
            "jeden tag",
            "immer",
            "oft",
        ],
    ),
    (
        "tell-your-day",
        D,
        "Raconter sa journée",
        "Raconter ce que tu as fait aujourd'hui ou hier, dans l'ordre.",
        "In the evening you ask the learner how their day went. Ask what they did first, "
        "then, and finally, and react with interest. Goal: the learner tells their day with "
        "at least three past events in order.",
        "A2",
        "C1",
        [
            "past simple",
            "yesterday",
            "-ed",
            "went",
            "did",
            "then",
            "perfekt",
            "gestern",
            "habe",
            "bin gegangen",
        ],
    ),
    (
        "weekend-story",
        D,
        "Raconter son week-end",
        "Raconter ton dernier week-end et dire si tu l'as aimé.",
        "Monday morning: you ask the learner about their last weekend. Ask where they went, "
        "who with, and what they liked. Goal: the learner tells their weekend in the past.",
        "A2",
        "C1",
        [
            "past simple",
            "last weekend",
            "weekend",
            "yesterday",
            "went",
            "-ed",
            "wochenende",
            "perfekt",
            "gestern",
        ],
    ),
    (
        "future-plans",
        D,
        "Parler de ses projets",
        "Dire ce que tu vas faire bientôt : vacances, études, week-end.",
        "You chat with the learner about the coming holidays. Ask what they are going to do, "
        "where they will go, and what they would like to try. Goal: the learner describes two "
        "plans for the future.",
        "A2",
        "C1",
        [
            "going to",
            "will",
            "future",
            "plan",
            "next",
            "tomorrow",
            "future simple",
            "werde",
            "möchte",
            "morgen",
            "nächste",
        ],
    ),
    (
        "at-the-airport",
        T,
        "À l'aéroport",
        "Enregistrer ton bagage et trouver ta porte d'embarquement.",
        "You work at the check-in desk of an airport. Ask for the passport and the "
        "destination, ask about luggage, give the gate number and the boarding time. Goal: "
        "the learner checks in and knows where and when to board.",
        "A2",
        "B2",
        [
            "airport",
            "flight",
            "passport",
            "luggage",
            "gate",
            "boarding",
            "flughafen",
            "flug",
            "koffer",
        ],
    ),
    (
        "at-the-hotel",
        T,
        "À l'hôtel",
        "Réserver ou prendre une chambre et poser des questions sur l'hôtel.",
        "You are the receptionist of a small hotel. Welcome the learner, ask how many nights "
        "and people, answer questions about breakfast and wifi. Goal: the learner gets a room "
        "and one piece of practical information.",
        "A1",
        "B2",
        [
            "hotel",
            "room",
            "night",
            "book",
            "reservation",
            "would like",
            "zimmer",
            "nacht",
            "möchte",
        ],
    ),
    (
        "at-the-restaurant",
        T,
        "Au restaurant",
        "Commander un repas et une boisson, puis demander l'addition.",
        "You are a waiter in a restaurant. Offer the menu, take the order (starter, main "
        "course, drink), answer a question about a dish, bring the bill. Goal: the learner "
        "orders a full meal politely and asks for the bill.",
        "A1",
        "B2",
        [
            "restaurant",
            "order",
            "menu",
            "would like",
            "can i have",
            "bill",
            "please",
            "möchte",
            "bestellen",
            "rechnung",
            "bitte",
        ],
    ),
    (
        "public-transport",
        T,
        "Les transports",
        "Acheter un billet et savoir quel bus ou train prendre.",
        "You sell tickets at a train and bus station. Ask where the learner wants to go, "
        "suggest a train or bus, give the price, the time and the platform. Goal: the learner "
        "buys the right ticket.",
        "A1",
        "B2",
        [
            "ticket",
            "train",
            "bus",
            "station",
            "platform",
            "how much",
            "fahrkarte",
            "zug",
            "bahnhof",
            "wie viel",
        ],
    ),
    (
        "ask-the-way",
        T,
        "Demander son chemin",
        "Demander comment aller à un endroit et comprendre l'itinéraire.",
        "You are a passer-by in a city centre. The learner is lost: answer their questions "
        "with simple directions (turn left, go straight on, it's next to...). Goal: the "
        "learner asks the way and repeats the directions.",
        "A1",
        "B2",
        [
            "where is",
            "left",
            "right",
            "straight",
            "next to",
            "near",
            "wo ist",
            "links",
            "rechts",
            "geradeaus",
        ],
    ),
    (
        "job-interview",
        W,
        "Entretien d'embauche",
        "Parler de ton parcours, de tes qualités et de tes motivations.",
        "You interview the learner for a job or an internship they choose. Ask about their "
        "studies, experience, strengths and why they want the job, one question at a time. "
        "Goal: the learner answers four interview questions with examples.",
        "B1",
        "C2",
        [
            "interview",
            "experience",
            "present perfect",
            "have worked",
            "strengths",
            "motivation",
            "vorstellungsgespräch",
            "erfahrung",
        ],
    ),
    (
        "team-meeting",
        W,
        "Réunion",
        "Donner ton avis et proposer une solution pendant une réunion.",
        "You lead a short team meeting about organising an event. Ask the learner for "
        "updates, ideas and a decision; disagree politely once. Goal: the learner makes a "
        "proposal and agrees on a next step.",
        "B1",
        "C2",
        [
            "meeting",
            "suggest",
            "should",
            "agree",
            "proposal",
            "deadline",
            "besprechung",
            "vorschlagen",
            "sollten",
        ],
    ),
    (
        "give-a-presentation",
        W,
        "Présentation",
        "Présenter un projet en quelques étapes et répondre à une question.",
        "You are in the audience of the learner's short presentation of a project of their "
        "choice. Invite them to present the goal, the steps and the result, then ask one "
        "follow-up question. Goal: the learner presents in a clear structure.",
        "B1",
        "C2",
        [
            "first",
            "then",
            "finally",
            "project",
            "result",
            "presentation",
            "zuerst",
            "dann",
            "projekt",
        ],
    ),
    (
        "talk-with-a-colleague",
        W,
        "Discussion avec un collègue",
        "Échanger avec un collègue sur le travail et s'organiser.",
        "You are the learner's colleague at the coffee machine. Chat about the week's work, "
        "a problem with a task and who will do what. Goal: the learner shares the work and "
        "plans the next task with you.",
        "A2",
        "C1",
        ["colleague", "work", "task", "will", "can you", "help", "kollege", "arbeit", "kannst du"],
    ),
    (
        "give-your-opinion",
        G,
        "Donner son opinion",
        "Dire ce que tu penses d'un sujet et justifier avec un exemple.",
        "You discuss an everyday topic with the learner (social media, sport at school, "
        "living in a city). Ask for their opinion and their reasons. Goal: the learner gives "
        "an opinion with two reasons.",
        "A2",
        "C2",
        ["i think", "in my opinion", "because", "opinion", "ich denke", "meiner meinung", "weil"],
    ),
    (
        "agree-disagree",
        G,
        "Être d'accord ou en désaccord",
        "Réagir à un avis : accepter, nuancer ou refuser poliment.",
        "You state opinions the learner may not share (homework is useless, summer is the "
        "best season...). Invite them to agree or disagree politely and explain. Goal: the "
        "learner agrees once and disagrees once with arguments.",
        "B1",
        "C2",
        [
            "agree",
            "disagree",
            "but",
            "however",
            "i see your point",
            "einverstanden",
            "aber",
            "stimmt",
        ],
    ),
    (
        "tell-an-experience",
        G,
        "Raconter une expérience",
        "Raconter un souvenir marquant : quand, où, ce qui s'est passé.",
        "Ask the learner about a memorable experience (a trip, a first time, a surprise). "
        "Ask when and where it happened, what happened and how they felt. Goal: the learner "
        "tells a complete story in the past.",
        "A2",
        "C2",
        [
            "past simple",
            "present perfect",
            "ever",
            "when i was",
            "-ed",
            "perfekt",
            "präteritum",
            "als ich",
        ],
    ),
    (
        "explain-a-problem",
        G,
        "Expliquer un problème",
        "Décrire un problème et demander de l'aide pour le régler.",
        "You work at a help desk (a shop, a phone company or a school office: the learner "
        "chooses). Ask what the problem is, since when, and propose a solution. Goal: the "
        "learner explains the problem clearly and agrees on a solution.",
        "A2",
        "C1",
        [
            "problem",
            "doesn't work",
            "broken",
            "since",
            "could you",
            "problem",
            "funktioniert nicht",
            "könnten sie",
        ],
    ),
    (
        "ask-for-information",
        G,
        "Demander des informations",
        "Poser des questions pour obtenir des informations pratiques.",
        "You work at a tourist office or a school reception. Answer the learner's questions "
        "about opening hours, prices and activities, and let them ask most of the questions. "
        "Goal: the learner obtains three pieces of information.",
        "A1",
        "B2",
        [
            "what time",
            "how much",
            "when",
            "where",
            "does",
            "question",
            "wann",
            "wie viel",
            "wo",
            "gibt es",
        ],
    ),
]


async def ensure_situations(session: AsyncSession) -> int:
    """Insert the library situations that do not exist yet (by slug). Returns how many."""
    existing = set((await session.scalars(select(Situation.slug))).all())
    added = 0
    for slug, category, title, objective, scenario, low, high, keywords in SITUATIONS:
        if slug in existing:
            continue
        session.add(
            Situation(
                id=uuid7(),
                slug=slug,
                category=category,
                title_fr=title,
                objective_fr=objective,
                scenario=scenario,
                min_level=low,
                max_level=high,
                keywords=keywords,
                scope=ContentScope.GLOBAL,
                school_id=None,
                is_active=True,
            )
        )
        added += 1
    await session.flush()
    return added


async def _main() -> None:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.core.config import get_settings
    from app.modules import models_registry  # noqa: F401  (registers every mapper)

    # Owner connection: reference data is an administrative operation outside RLS.
    engine = create_async_engine(get_settings().migration_database_url)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            added = await ensure_situations(session)
            await session.commit()
    finally:
        await engine.dispose()
    print(f"{added} situation(s) added")


if __name__ == "__main__":
    asyncio.run(_main())
