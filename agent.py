"""Extraktion von Terminanfragen; niemals Schreiboperationen."""
from datetime import datetime
from zoneinfo import ZoneInfo

from ollama import Client, ResponseError
from pydantic import ValidationError
from pydantic import BaseModel, Field

TZ = ZoneInfo("Europe/Berlin")


class EventDraft(BaseModel):
    is_event: bool = Field(description="Ob überhaupt ein Termin/eine Einladung gemeint ist")
    title: str = Field(description="Kurzer deutscher Titel; leer, falls kein Termin")
    date: str | None = Field(description="ISO-Datum YYYY-MM-DD oder null, wenn unklar")
    date_certain: bool = Field(description="true, wenn das Datum unmissverständlich ist")
    start_time: str | None = Field(description="HH:MM oder null, wenn nicht genau genannt")
    end_time: str | None = Field(description="HH:MM oder null, wenn nicht genau genannt")
    location: str = Field(description="Ort, wenn genannt, sonst leer")
    description: str = Field(description="Kurze Kontextbeschreibung")
    tentative: bool = Field(description="true, wenn nur Anfrage/noch keine Zusage")
    questions: list[str] = Field(description="Offene Rückfragen für Nutzer")


def parse_message(message: str, model: str) -> EventDraft:
    if not message.strip():
        raise ValueError("Bitte zuerst eine Nachricht eingeben.")
    now = datetime.now(TZ).isoformat(timespec="minutes")
    instructions = (
        "Extrahiere deutsche Kalendereinträge aus Nachrichten. "
        "Heute in Europe/Berlin: " + now + ". "
        "Verwende nur konkrete Uhrzeiten, die im Text tatsächlich genannt werden. "
        "Formulierungen wie 'früh', 'vormittags', 'nachmittags', 'abends' sind KEINE exakten Uhrzeiten: null. "
        "Bei 'am 28.' wähle nur dann den kommenden 28. des Monats, wenn dies plausibel ist; "
        "markiere date_certain=false, wenn Jahr/Monat nicht ausdrücklich genannt wurden. "
        "Bei einer Frage 'Hast du Zeit?' ist tentative=true. "
        "Keine erfundenen Orte, Personen oder Zeiten. Wenn unklar, Rückfragen erstellen. "
        "Fasse die originale Nachricht sachlich in der Beschreibung zusammen. "
        "Gib strenge typisierte Daten zurück."
    )
    # No cloud fallback: ONLY the local Ollama daemon may process private messages.
    # ollama-python uses the explicit loopback address rather than a remote service.
    client = Client(host="http://127.0.0.1:11434", timeout=120)
    try:
        response = client.chat(
            model=model,
            messages=[
                {"role": "system", "content": instructions},
                {"role": "user", "content": message},
            ],
            format=EventDraft.model_json_schema(),
            options={"temperature": 0},
            think=False,
        )
    except (ConnectionError, OSError) as exc:
        raise RuntimeError(
            "Ollama ist nicht erreichbar. Bitte Ollama starten und prüfen, "
            "ob http://127.0.0.1:11434 erreichbar ist."
        ) from exc
    except ResponseError as exc:
        raise RuntimeError(
            f"Ollama-Fehler: {exc}. Ist das Modell '{model}' heruntergeladen? "
            f"Teste: ollama pull {model}"
        ) from exc
    try:
        return EventDraft.model_validate_json(response.message.content)
    except (ValidationError, ValueError) as exc:
        raise RuntimeError("Das lokale Modell hat kein gültiges Terminformat geliefert. Bitte noch einmal analysieren.") from exc
