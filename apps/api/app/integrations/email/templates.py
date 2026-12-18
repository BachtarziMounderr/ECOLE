"""French e-mail templates (plain text + minimal HTML). No tracking pixels."""

from html import escape

from app.core.config import get_settings
from app.integrations.email.sender import OutgoingEmail


def _wrap(title: str, paragraphs: list[str], action: tuple[str, str] | None = None) -> str:
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    if action:
        label, url = action
        body += f'<p><a href="{escape(url, quote=True)}">{escape(label)}</a></p>'
    return (
        '<!doctype html><html lang="fr"><body style="font-family:sans-serif;line-height:1.5">'
        f'<h1 style="font-size:20px">{escape(title)}</h1>{body}'
        '<p style="color:#555;font-size:13px">Lingua AI</p></body></html>'
    )


def email_verification(to: str, first_name: str, token: str) -> OutgoingEmail:
    url = f"{get_settings().public_base_url}/verify-email?token={token}"
    text = (
        f"Bonjour {first_name},\n\nConfirmez votre adresse e-mail pour activer votre compte "
        f"Lingua AI :\n{url}\n\nCe lien est valable 24 heures. Si vous n'êtes pas à l'origine "
        "de cette inscription, ignorez ce message."
    )
    html = _wrap(
        "Confirmez votre adresse e-mail",
        [f"Bonjour {escape(first_name)},", "Ce lien est valable 24 heures."],
        ("Confirmer mon adresse", url),
    )
    return OutgoingEmail(to, "Confirmez votre adresse e-mail", text, html, "email_verification")


def password_reset(to: str, first_name: str, token: str) -> OutgoingEmail:
    url = f"{get_settings().public_base_url}/reset-password?token={token}"
    text = (
        f"Bonjour {first_name},\n\nPour choisir un nouveau mot de passe, ouvrez ce lien :\n"
        f"{url}\n\n"
        "Ce lien est valable 30 minutes et ne peut servir qu'une fois. Si vous n'avez rien "
        "demandé, ignorez ce message : votre mot de passe reste inchangé."
    )
    html = _wrap(
        "Réinitialisation du mot de passe",
        [f"Bonjour {escape(first_name)},", "Ce lien est valable 30 minutes."],
        ("Choisir un nouveau mot de passe", url),
    )
    return OutgoingEmail(to, "Réinitialisation de votre mot de passe", text, html, "password_reset")


def welcome_with_temporary_password(
    to: str, first_name: str, login: str, temporary_password: str, school_name: str
) -> OutgoingEmail:
    """§24 welcome e-mail (DEC-034: temporary password expires after 7 days)."""
    url = f"{get_settings().public_base_url}/login"
    text = (
        f"Bonjour {first_name},\n\n{school_name} vous a créé un compte Lingua AI.\n\n"
        f"Identifiant : {login}\nMot de passe temporaire : {temporary_password}\n"
        f"Connexion : {url}\n\nLors de votre première connexion, vous choisirez votre mot de "
        "passe personnel. Ce mot de passe temporaire expire dans 7 jours et ne sert qu'une fois."
    )
    html = _wrap(
        "Bienvenue sur Lingua AI",
        [
            f"Bonjour {escape(first_name)},",
            f"{escape(school_name)} vous a créé un compte.",
            f"Identifiant : <strong>{escape(login)}</strong><br>"
            f"Mot de passe temporaire : <strong>{escape(temporary_password)}</strong>",
            "Il expire dans 7 jours. Vous choisirez votre mot de passe à la première connexion.",
        ],
        ("Se connecter", url),
    )
    return OutgoingEmail(to, "Votre compte Lingua AI", text, html, "welcome")


def added_to_class(to: str, first_name: str, school_name: str, class_name: str) -> OutgoingEmail:
    """An existing learner account was linked to a school class (DEC-005, §23)."""
    url = f"{get_settings().public_base_url}/login"
    text = (
        f"Bonjour {first_name},\n\n{school_name} vous a inscrit(e) à la classe « {class_name} » "
        f"sur Lingua AI. Vous la retrouverez en vous connectant avec votre compte habituel :\n"
        f"{url}\n\nSi vous ne connaissez pas cette école, signalez-le-nous en répondant à ce "
        "message."
    )
    html = _wrap(
        "Nouvelle classe sur Lingua AI",
        [
            f"Bonjour {escape(first_name)},",
            f"{escape(school_name)} vous a inscrit(e) à la classe "
            f"« {escape(class_name)} ». Connectez-vous avec votre compte habituel.",
        ],
        ("Me connecter", url),
    )
    return OutgoingEmail(to, "Vous avez rejoint une classe", text, html, kind="added_to_class")


def join_with_existing_account(to: str, first_name: str, school_name: str) -> OutgoingEmail:
    """Someone used an invitation code with an e-mail that already has an account: no second
    account; the owner joins from their own space (no account enumeration on /auth/join)."""
    url = f"{get_settings().public_base_url}/login"
    text = (
        f"Bonjour {first_name},\n\nUne inscription à {school_name} a été demandée avec votre "
        "adresse e-mail, qui possède déjà un compte Lingua AI. Connectez-vous avec ce compte, "
        "puis choisissez « Rejoindre une classe » et saisissez le code remis par votre école :\n"
        f"{url}\n\nSi vous n'êtes pas à l'origine de cette demande, ignorez ce message."
    )
    html = _wrap(
        "Vous avez déjà un compte",
        [
            f"Bonjour {escape(first_name)},",
            f"Une inscription à {escape(school_name)} a été demandée avec votre adresse, qui "
            "possède déjà un compte. Connectez-vous, puis choisissez « Rejoindre une classe » "
            "et saisissez le code remis par votre école.",
            "Si vous n'êtes pas à l'origine de cette demande, ignorez ce message.",
        ],
        ("Me connecter", url),
    )
    return OutgoingEmail(to, "Vous avez déjà un compte Lingua AI", text, html, kind="join_existing")
