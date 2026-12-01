# Kalender-Agent – lokale KI mit Ollama (Windows 11)

WhatsApp-Nachricht/E-Mail kopieren → lokal mit Ollama analysieren → Vorschlag prüfen und ändern → **explizit bestätigen** → Google Kalender. Keine KI-Cloud notwendig.

## 1. Ollama installieren und Modell laden

1. Installiere **Ollama für Windows** von https://ollama.com/download/windows.
2. Öffne PowerShell und führe aus:

   ```powershell
   ollama pull qwen3:4b
   ollama list
   ```

3. Prüfe, ob Ollama im Infobereich läuft. Ein separater `ollama serve`-Aufruf ist normalerweise nicht nötig, wenn die Windows-Anwendung Ollama schon gestartet hat. Zum Testen: `ollama run qwen3:4b` und eine Frage eintippen, danach mit `/bye` beenden.
4. **Datenschutz:** Nutze ausschließlich lokale Modelle (`qwen3:4b`, kein Cloud-Modell). Der Agent verbindet sich fest mit `127.0.0.1:11434` und verwendet keine externe KI-API. Das Herunterladen von Modell-Dateien benötigt Internetzugang; die eigentliche Inferenz nicht. Die Ollama-Konfiguration sollte nicht für andere Geräte im Netzwerk freigegeben werden.

## 2. Python-App installieren

1. Windows 11 und Python 3.12 werden vorausgesetzt.
2. ZIP entpacken, z. B. nach `C:\Users\<Name>\KalenderAgent`.
3. `setup.bat` ausführen. Bei bereits eingerichteter früherer Version führt dies die Installation erneut aus und aktualisiert die Abhängigkeiten.
4. Die Datei `.env` enthält `OLLAMA_MODEL=qwen3:4b`; wenn du eine ältere `.env` hast, füge diesen Wert hinzu. Ein OpenAI-API-Key wird **nicht mehr benötigt**.

## 3. Google-Kalender-API einrichten (einmalig)

1. https://console.cloud.google.com/ öffnen, Projekt erstellen oder wählen.
2. **APIs & Services → Library**: Google Calendar API aktivieren.
3. Unter **Google Auth Platform** (Branding, Audience, Data Access) OAuth konfigurieren. Falls im externen Testmodus, eigene Gmail-Adresse unter Testnutzern hinzufügen.
4. **Clients → Create client → Desktop app**, JSON-Datei herunterladen und als `credentials.json` im Projektordner ablegen.
5. Beim ersten Speichern startet der Browser den Google-OAuth-Login. Das lokale Zugriffstoken liegt anschließend unter `%LOCALAPPDATA%\KalenderAgent\token.json`. Dieses Token und `credentials.json` nicht weitergeben oder in Git einchecken. Bei Googles OAuth-Testmodus kann später eine erneute Anmeldung notwendig werden.

Anleitungen: https://developers.google.com/workspace/calendar/api/quickstart/python und https://developers.google.com/workspace/calendar/api/guides/create-events

## 4. Benutzung

1. `start.bat` doppelklicken.
2. Nachricht einfügen und **Nachricht analysieren** klicken. Ollama läuft **lokal auf deinem PC**.
3. Vorschlag (Titel, Datum, Start- und Endzeit, Ort, Notizen, vorläufiger Status) kontrollieren. Fehlende Angaben manuell ergänzen, beide Prüfhäkchen setzen.
4. **Nach Bestätigung in Google Kalender eintragen** klicken und im Dialog mit **Ja** bestätigen.
5. Den Termin in Outlook/Google Kalender kontrollieren.

Die App bleibt im Windows-Infobereich unter `^` erreichbar; schließen versteckt sie, Beenden über das Tray-Menü. Optional eine Verknüpfung zu `start.bat` in `Win+R → shell:startup` für Autostart ablegen.

## Datenschutz / Grenzen

- **KI-Auswertung lokal:** Originalnachrichten werden ausschließlich an die lokale Ollama-Schnittstelle auf `127.0.0.1:11434` übertragen. Kein OpenAI-Key, keine OpenAI-API, keine Cloud-Modell-Ausweichlösung.
- **Google bleibt Cloud:** Bei deiner Freigabe werden Titel, Datum, Uhrzeit, Ort und Notizen an Google Kalender übertragen. Entferne private Details über andere Personen aus dem Eintrag, wenn du sie dort nicht speichern möchtest. Google Kalender/Outlook-Synchronisierung läuft wie bisher über die jeweiligen Anbieter.
- Die App speichert Nachrichten nicht in einer eigenen Datenbank, speichert aber ein OAuth-Token für Google lokal. Text bleibt bis zum Schließen in der geöffneten App.
- Kein automatisches Auslesen von WhatsApp- oder E-Mail-Konten, keine Einladung anderer Personen.
- Vor jeder Erstellung ist eine zweite Bestätigung nötig. Unklare Daten müssen überprüft werden.
- Noch keine Termin-Kollisionserkennung oder Erkennung bereits eingetragener Duplikate; Zeiten nur innerhalb eines Tages.
- Die Qualität kleiner lokaler Modelle schwankt. Angaben immer gegen den Originaltext prüfen.
