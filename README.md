# Sonnenbatterie Lokal für Home Assistant

Liest die Werte der sonnenBatterie aus `http://<IP>/api/v1/status`, ohne
Benutzer, Passwort oder Token. Nur lesend: Die Batterie lässt sich darüber nicht steuern.

Benötigt Home Assistant 2024.11 oder neuer.

## Installation

1. Dieses Repository in Home Assistant hinzufügen:
   - **Home Assistant ab 2026.11:** **Einstellungen > Marketplace > Add from
     link**, `https://github.com/UMA-111/ha_sonnenbatterie_local` eintragen, Typ **Integration**.
   - **Ältere Versionen mit HACS:** **HACS > Drei-Punkte-Menü >
     Benutzerdefinierte Repositories**, `https://github.com/UMA-111/ha_sonnenbatterie_local`
     eintragen, Typ **Integration**.
2. "Sonnenbatterie Lokal" in der Liste öffnen und installieren.
3. Home Assistant neu starten.
4. **Einstellungen > Geräte & Dienste > Integration hinzufügen**, nach
   "Sonnenbatterie Lokal" suchen und die IP-Adresse der Batterie eingeben.

Ohne Marketplace und HACS: den Ordner `custom_components/sonnenbatterie_local`
nach `/config/custom_components/` kopieren und bei Schritt 3 weitermachen.

IP-Adresse und Abfrageintervall lassen sich später im Drei-Punkte-Menü des
Eintrags über **Neu konfigurieren** ändern.

## Vorzeichen

| Entität | JSON-Feld | positiv | negativ |
|---|---|---|---|
| Netzleistung | `GridFeedIn_W` | Einspeisung | Bezug |
| Batterieleistung | `Pac_total_W` | Entladen | Laden |

Netzbezug, Netzeinspeisung, Ladeleistung und Entladeleistung gibt es zusätzlich
als eigene, immer positive Werte.

## Energie-Dashboard

Die API liefert nur Leistungen (W), keine Zähler. Die Entitäten "Energie ..."
(kWh) summiert die Integration daraus auf. Sie beginnen bei 0, sind Näherungen
und ersetzen keinen geeichten Zähler. Lücken über 10 Minuten (Ausfall,
Home Assistant aus) werden nicht mitgezählt.

## Bisherige Verläufe weiterführen

1. Entitäts-IDs der alten Integration notieren, die in Dashboards und
   Automationen verwendet werden.
2. Den Eintrag der alten Integration löschen.
3. Den neuen Entitäten die alten IDs geben (Entität öffnen > Zahnrad >
   Entitäts-ID).

Dashboards und Automationen funktionieren dann unverändert, und Home Assistant
führt den Verlauf unter der alten ID in der Regel weiter. Vorher ein Backup anlegen.

## Entwicklung

`pip install pytest-homeassistant-custom-component && pytest`
