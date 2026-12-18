"""Demo: a teacher builds three English courses from PDF worksheets, through the public API.

Usage (full stack running, demo data loaded):
    uv run python -m app.seeds.pdf_courses --pdf-dir ../.. [--base-url http://localhost:8088]

It acts exactly like the teacher's screens would, as `prof.anglais@demo.example.com`:
uploads each PDF, creates the course and its lessons (the teacher's own explanation of the
rule, the worksheet attached), asks the AI for exercise drafts from the lesson, publishes the
drafts (the review a teacher would do), publishes the course and assigns it to classes. The AI
used is the one configured on the server (mock without GEMINI_API_KEY, Gemini with it).
Courses whose title already exists for this teacher are skipped (use --replace to archive
and rebuild them)."""

import argparse
import sys
import time
import uuid
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any

import httpx

TEACHER = "prof.anglais@demo.example.com"
PASSWORD = "Lingua-Demo-2026"  # noqa: S105 - published demo password (README)


@dataclass
class LessonPlan:
    title: str
    objective: str
    text: str
    examples: list[tuple[str, str]] = field(default_factory=list)
    with_pdf: bool = False


@dataclass
class CoursePlan:
    pdf: str
    title: str
    description: str
    level: str
    classes: list[str]  # class names of the teacher
    lessons: list[LessonPlan]


B1 = "Anglais B1 — Terminale"
A2 = "Anglais A2 — Seconde"

COURSES = [
    CoursePlan(
        pdf="Past-Simple-A1-Students-worksheet.pdf",
        title="Past simple — le prétérit",
        description="Raconter des événements passés : verbes réguliers, irréguliers et forme "
        "négative. Fiche d'exercices de l'Université du Kent jointe.",
        level="A2",
        classes=[A2, B1],
        lessons=[
            LessonPlan(
                title="Regular verbs: add -ed",
                objective="Mettre un verbe régulier au prétérit pour parler d'un événement passé.",
                text=(
                    "We use the past simple to talk about finished events in the past, with time "
                    "words like **yesterday**, **last week** or **last year**.\n\n"
                    "To make the past simple of a regular verb, we add **-ed** to the verb: "
                    "work → worked, watch → watched, play → played, talk → talked, "
                    "finish → finished, listen → listened, start → started.\n\n"
                    "If a verb ends with **-e**, we only add **-d**: like → liked, live → lived, "
                    "use → used.\n\n"
                    "The past simple is the same for every person: I worked, you worked, she "
                    "worked, they worked."
                ),
                examples=[
                    ("Yesterday, we listened to music.", "Hier, nous avons écouté de la musique."),
                    (
                        "Last year, Tony lived in Canterbury.",
                        "L'an dernier, Tony vivait à Canterbury.",
                    ),
                    ("I liked the film yesterday.", "J'ai aimé le film hier."),
                ],
                with_pdf=True,
            ),
            LessonPlan(
                title="Irregular verbs and the verb to be",
                objective="Utiliser was / were et les verbes irréguliers les plus courants.",
                text=(
                    "Some verbs are irregular: their past simple form must be learnt.\n\n"
                    "The verb **to be** has two forms in the past: I was, he was, she was, it was; "
                    "you were, we were, they were.\n\n"
                    "Other common irregular verbs: have → had, do → did, go → went, buy → bought, "
                    "eat → ate, see → saw, come → came.\n\n"
                    "Example: Yesterday, Clara bought food. Last week, they went to the gym. "
                    "Last year, we were students."
                ),
                examples=[
                    ("Yesterday, I was happy.", "Hier, j'étais content."),
                    (
                        "Last week, the dog had a toy.",
                        "La semaine dernière, le chien avait un jouet.",
                    ),
                    ("They ate a burger and fries.", "Ils ont mangé un burger et des frites."),
                ],
            ),
            LessonPlan(
                title="Negative sentences: did not",
                objective="Former une phrase négative au prétérit avec did not + base verbale.",
                text=(
                    "To make a negative sentence in the past simple, we use **did not** (didn't) "
                    "before the verb. The verb goes back to its base form.\n\n"
                    "I liked the film. → I did not like the film.\n"
                    "We used the phone. → We did not use the phone.\n"
                    "They ate the cake. → They did not eat the cake.\n\n"
                    'Be careful: we never say "I did not went" or "I went not". '
                    'The correct sentence is "I did not go to school last week".'
                ),
                examples=[
                    ("She did not finish school.", "Elle n'a pas fini l'école."),
                    ("I didn't watch a film yesterday.", "Je n'ai pas regardé de film hier."),
                ],
            ),
        ],
    ),
    CoursePlan(
        pdf="Future Tense - Simple Future Tense.pdf",
        title="Simple future: will and going to",
        description="Parler de l'avenir avec will et be going to, à la forme affirmative et "
        "négative. Fiche d'exercices jointe.",
        level="B1",
        classes=[B1],
        lessons=[
            LessonPlan(
                title="The future with will",
                objective="Exprimer une action future avec will + base verbale.",
                text=(
                    "The simple future describes an action that happens once in the future. "
                    "Verb endings do not change: we use **will** + the base form of the verb, "
                    "for every person.\n\n"
                    "Subject + will + verb: He will clean his room in a few hours. I will do my "
                    "homework tomorrow. We will ride the bus to work next week.\n\n"
                    "In questions, will comes before the subject: When will Jane be old enough "
                    "to drive?"
                ),
                examples=[
                    ("He will eat roast beef for dinner.", "Il mangera du rôti de bœuf au dîner."),
                    (
                        "My sister will probably go to camp this summer.",
                        "Ma sœur ira sans doute en colonie cet été.",
                    ),
                ],
                with_pdf=True,
            ),
            LessonPlan(
                title="The future with be going to",
                objective="Exprimer une intention ou une prévision avec am / is / are going to.",
                text=(
                    "We can also use **be going to** + verb to talk about the future, for plans "
                    "and for things we can see coming.\n\n"
                    "The verb to be changes with the subject: I am going to; he, she, it is going "
                    "to; you, we, they are going to.\n\n"
                    "Example: I am going to play in the game tomorrow. It is going to be sunny "
                    "today. This weekend we are going to study for the Spanish test."
                ),
                examples=[
                    (
                        "Our family is going to move to Alaska.",
                        "Notre famille va déménager en Alaska.",
                    ),
                    ("They are going to run four miles.", "Ils vont courir six kilomètres."),
                ],
            ),
            LessonPlan(
                title="Negative future: will not and not going to",
                objective="Mettre une phrase au futur à la forme négative.",
                text=(
                    "To make the future negative, add **not** after will, or before going to.\n\n"
                    "We will not run in the race tomorrow. (will not = won't)\n"
                    "Jason is not going to play guitar tonight.\n\n"
                    "Jane will not quit her job on Monday. Yuki is not going to come to the movie "
                    "with us."
                ),
                examples=[
                    ("We won't be late.", "Nous ne serons pas en retard."),
                    (
                        "I'm not going to watch TV tonight.",
                        "Je ne vais pas regarder la télé ce soir.",
                    ),
                ],
            ),
        ],
    ),
    CoursePlan(
        pdf="present_simple_or_simple_future.pdf",
        title="Present simple or simple future?",
        description="Choisir entre présent simple et futur : les propositions de temps (when, "
        "as soon as, until...) et les prévisions. Fiche d'exercices jointe.",
        level="B1",
        classes=[B1],
        lessons=[
            LessonPlan(
                title="Time clauses: when, as soon as, until + present",
                objective="Employer le présent simple après when, as soon as, until, before, after "
                "pour parler du futur.",
                text=(
                    "After time words like **when**, **as soon as**, **until**, **before** and "
                    "**after**, we use the **present simple** to talk about the future, "
                    "not will.\n\n"
                    "I'll call you when I arrive at my hotel. (not: when I will arrive)\n"
                    "Please wait here until the nurse calls you.\n"
                    "Let's eat dinner when John gets here.\n"
                    "Jenny will come here after she finishes work.\n\n"
                    "The main clause can use will: He'll text you as soon as he's on the bus."
                ),
                examples=[
                    (
                        "Before you leave, please lock the door.",
                        "Avant de partir, ferme la porte à clé.",
                    ),
                    (
                        "John will study until he knows all the answers.",
                        "John étudiera jusqu'à connaître toutes les réponses.",
                    ),
                ],
                with_pdf=True,
            ),
            LessonPlan(
                title="Predictions, decisions and plans with will",
                objective="Utiliser will pour une prévision, une décision prise sur le moment ou "
                "une promesse.",
                text=(
                    "We use **will** for predictions, often after I think: She thinks that it "
                    "will rain next weekend. I think that the team will win the next match.\n\n"
                    "We also use will for decisions made at the moment of speaking and for "
                    "promises: I'll wait until you're finished. I'll come to meet you at the "
                    "station next weekend. I'll give up smoking!\n\n"
                    "Short form: I will = I'll, she will = she'll, will not = won't."
                ),
                examples=[
                    ("I'll get up early tomorrow morning.", "Je me lèverai tôt demain matin."),
                    ("She'll let us know later.", "Elle nous préviendra plus tard."),
                ],
            ),
        ],
    ),
]


class Client:
    """Same-origin API client. Cookies are kept by hand: the `__Host-` cookies are Secure, and
    the local stack is served over plain http on localhost."""

    def __init__(self, base_url: str) -> None:
        self.http = httpx.Client(base_url=base_url, timeout=60)
        self.cookies: dict[str, str] = {}

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        headers = dict(kwargs.pop("headers", {}) or {})
        if self.cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if method != "GET" and "__Host-csrf" in self.cookies:
            headers["X-CSRF-Token"] = self.cookies["__Host-csrf"]
        resp = self.http.request(method, f"/api/v1{url}", headers=headers, **kwargs)
        for raw in resp.headers.get_list("set-cookie"):
            jar: SimpleCookie = SimpleCookie()
            jar.load(raw)
            for name, morsel in jar.items():
                self.cookies[name] = morsel.value
        return resp

    def ok(self, method: str, url: str, **kwargs: Any) -> Any:
        resp = self.request(method, url, **kwargs)
        if resp.status_code >= 400:
            raise SystemExit(f"{method} {url} → {resp.status_code} {resp.text[:400]}")
        return resp.json() if resp.content else None


def wait(client: Client, url: str, done: Any, what: str, timeout: float = 240) -> Any:
    deadline = time.monotonic() + timeout
    while True:
        data = client.ok("GET", url)
        if done(data):
            return data
        if time.monotonic() > deadline:
            raise SystemExit(f"Timed out waiting for {what}")
        time.sleep(1.5)


def ai_drafts(client: Client, lesson_id: str, usage: str, count: int) -> dict[str, Any]:
    job = client.ok(
        "POST",
        f"/content/lessons/{lesson_id}/ai-jobs",
        json={
            "kind": "exercises",
            "source": "lesson_text",
            "params": {
                "count": count,
                "usage": usage,
                "types": ["mcq", "fill_blank", "ordering", "short_answer", "matching"],
            },
        },
        headers={"Idempotency-Key": f"demo-{uuid.uuid4()}"},
    )
    return dict(
        wait(
            client,
            f"/content/ai-jobs/{job['id']}",
            lambda j: j["status"] in ("succeeded", "failed"),
            "AI drafts",
        )
    )


def build(client: Client, plan: CoursePlan, pdf_dir: Path, classes: dict[str, str]) -> None:
    pdf_path = pdf_dir / plan.pdf
    if not pdf_path.is_file():
        print(f"  ! PDF introuvable : {pdf_path} — cours ignoré")
        return
    with pdf_path.open("rb") as handle:
        doc = client.ok(
            "POST", "/content/documents", files={"file": (plan.pdf, handle, "application/pdf")}
        )
    doc = wait(
        client,
        f"/content/documents/{doc['id']}",
        lambda d: d["extraction_status"] != "pending",
        "PDF extraction",
    )
    print(f"  PDF « {plan.pdf} » : {doc['page_count']} page(s), texte {doc['extraction_status']}")
    course = client.ok(
        "POST",
        "/content/courses",
        json={
            "language_code": "en",
            "cefr_level": plan.level,
            "title": plan.title,
            "description": plan.description,
        },
    )
    for lesson_plan in plan.lessons:
        lesson = client.ok(
            "POST",
            f"/content/courses/{course['id']}/lessons",
            json={"title": lesson_plan.title, "objective": lesson_plan.objective},
        )
        lid = lesson["id"]
        client.ok(
            "POST",
            f"/content/lessons/{lid}/blocks",
            json={"kind": "text", "body": {"text": lesson_plan.text}},
        )
        for sentence, translation in lesson_plan.examples:
            client.ok(
                "POST",
                f"/content/lessons/{lid}/blocks",
                json={"kind": "example", "body": {"text": sentence, "translation": translation}},
            )
        if lesson_plan.with_pdf:
            client.ok(
                "POST",
                f"/content/lessons/{lid}/blocks",
                json={"kind": "document", "body": {"document_id": doc["id"]}},
            )
        created: list[str] = []
        for usage, count in (("assessment", 5), ("practice", 5)):
            job = ai_drafts(client, lid, usage, count)
            summary = job["result_summary"]
            if job["status"] == "failed":
                print(f"    ! IA ({usage}) en échec : {job['error_code']}")
                continue
            created += summary.get("created_exercise_ids", [])
            print(
                f"    {lesson_plan.title} — IA {usage} : "
                f"{len(summary.get('created_exercise_ids', []))} brouillon(s), "
                f"{len(summary.get('rejected_items', []))} écarté(s) ({job.get('prompt_version')})"
            )
        published = 0
        for exercise_id in created:  # the teacher's review: publish what is publishable
            resp = client.request("POST", f"/content/exercises/{exercise_id}/publish")
            published += resp.status_code == 200
        print(f"    {published}/{len(created)} exercice(s) publié(s)")
    resp = client.request("POST", f"/content/courses/{course['id']}/publish")
    if resp.status_code != 200:
        print(f"  ! Cours non publiable : {resp.text[:400]}")
        return
    for name in plan.classes:
        if name in classes:
            client.ok(
                "POST",
                f"/content/courses/{course['id']}/assignments",
                json={"class_id": classes[name]},
            )
    print(f"  Cours « {plan.title} » publié et attribué à : {', '.join(plan.classes)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base-url", default="http://localhost:8088")
    parser.add_argument("--pdf-dir", type=Path, required=True)
    parser.add_argument("--replace", action="store_true", help="archive and rebuild")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    client = Client(args.base_url)
    client.ok("POST", "/auth/login", json={"login": TEACHER, "password": PASSWORD})
    classes = {c["name"]: c["id"] for c in client.ok("GET", "/teach/classes")}
    existing = client.ok("GET", "/content/courses", params={"mine": "true", "limit": 100})
    by_title = {c["title"]: c for c in existing["items"] if c["status"] != "archived"}
    for plan in COURSES:
        print(f"• {plan.title}")
        if plan.title in by_title:
            if not args.replace:
                print("  déjà présent — ignoré (--replace pour le reconstruire)")
                continue
            client.ok("DELETE", f"/content/courses/{by_title[plan.title]['id']}")
        build(client, plan, args.pdf_dir, classes)


if __name__ == "__main__":
    main()
