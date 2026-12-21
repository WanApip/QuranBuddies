"""Bounded, per-session context; never stores raw assistant output."""
from dataclasses import dataclass
import re
from .evidence_formatter import valid_verse_id

@dataclass
class Context:
    topic: str = ''
    language: str = ''
    intent: str = ''
    verse_id: str | None = None
    translation_language: str | None = None

    def reset(self):
        self.topic = self.language = self.intent = ''
        self.verse_id = None
        self.translation_language = None

# Full matches deliberately avoid treating arbitrary new questions as follow-ups.

PATTERNS = {
    "simplify": (
        r"saya masih tak faham|saya tidak faham|"
        r"i still don.t understand|explain more simply|"
        r"explain it more simply|simplify it|"
        r"make it simpler|terangkan semula|"
        r"terangkan dengan lebih mudah|mudahkan penerangan"
    ),
    "summarize": (
        r"ringkaskan jawapan tadi|ringkaskan|"
        r"summarize the previous answer|"
        r"summarise the previous answer|"
        r"summarize it|summarise it|"
        r"give me a summary"
    ),
    "examples": (
        r"berikan contoh|beri contoh|bagi contoh|"
        r"give an example|give examples|"
        r"give me an example|show me an example"
    ),
    "elaborate": (
        r"boleh terangkan lebih lanjut|"
        r"terangkan lebih lanjut|huraikan lagi|"
        r"explain further|tell me more|"
        r"elaborate|explain in more detail"
    ),
    "en": (
        r"explain in english|in english|"
        r"english please|answer in english|"
        r"dalam bahasa inggeris"
    ),
    "ms": (
        r"terangkan dalam bahasa melayu|"
        r"dalam bahasa melayu|in malay|"
        r"malay please|answer in malay|"
        r"bahasa melayu"
    ),
    "next": (
        r"ayat seterusnya|ayat berikutnya|"
        r"next verse|show the next verse"
    ),
}


def resolve(message, ctx):
    normalized = re.sub(r'[.!?]+$', '', message.strip().casefold()).strip()
    normalized = re.sub(
        r"^(?:please|tolong)\s+",
        "",
        normalized,
    )

    normalized = re.sub(
        r",?\s+(?:please|tolong)$",
        "",
        normalized,
    ).strip()

    action = next(
        (
            key for key, pattern in PATTERNS.items()
            if re.fullmatch(pattern, normalized)
        ),
        None,
    )
    if not action:
        return {'action':None,'query':message,'language':None,'missing':False}
    lang = (
        action
        if action in {"en", "ms"}
        else (
            "ms"
            if re.match(
                r"saya|ringkaskan|berikan|beri|bagi|boleh|ayat|terangkan|dalam|mudahkan|huraikan",
                normalized,
            )
            else "en"
        )
    )
    if not ctx.topic:
        return {'action':action,'query':message,'language':lang,'missing':True}
    query = ctx.topic
    if action == 'next':
        if (
            not valid_verse_id(ctx.verse_id)
            or ctx.intent not in {
                "translation",
                "verse_read",
                "tajweed_verse",
            }
        ):
            return {'action':action,'query':message,'language':lang,'missing':True}
        s,a = map(int, ctx.verse_id.split(':'))
        vid = f'{s}:{a+1}'
        if not valid_verse_id(vid):
            return {'action':action,'query':message,'language':lang,'missing':True}
        if ctx.intent == "translation":

            query = (
                f"Translate {vid}"
                if lang == "en"
                else f"Terjemahkan {vid}"
            )

        elif ctx.intent == "verse_read":

            query = (
                f"Read verse {vid}"
                if lang == "en"
                else f"Baca ayat {vid}"
            )

        else:

            query = (
                f"Show Tajweed rules for {vid}"
                if lang == "en"
                else f"Tunjukkan hukum Tajwid {vid}"
            )
    result = {
        'action': action,
        'query': query,
        'language': lang,
        'missing': False,
    }

    if ctx.intent == "translation":

        if action in {"en", "ms"}:
            result["translation_language"] = action

        elif ctx.translation_language in {"en", "ms"}:
            result["translation_language"] = ctx.translation_language

    return result
