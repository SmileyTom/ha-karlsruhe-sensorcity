# Karlsruhe Sensor City — Home Assistant Integration

<!-- ha-marketplace:exclude-start -->
[![Validate](https://github.com/SmileyTom/ha-karlsruhe-sensorcity/actions/workflows/validate.yml/badge.svg)](https://github.com/SmileyTom/ha-karlsruhe-sensorcity/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/SmileyTom/ha-karlsruhe-sensorcity)](https://github.com/SmileyTom/ha-karlsruhe-sensorcity/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-☕-yellow)](https://buymeacoffee.com/smileytom)
<!-- ha-marketplace:exclude-end -->

Holt aktuelle Messwerte der rund 200 Sensoren des [Karlsruhe Sensor City Geoportals](https://geoportal.karlsruhe.de/sensorcity/Dashboard/) in Home Assistant: Wind, Temperatur und Wetter, Bodenfeuchte, Regen und Wasserpegel.

## Unterstützte Sensortypen

| Typ | Anzahl* | Messwerte |
|-----|--------:|-----------|
| **Wind** | 7 | Windgeschwindigkeit (Ø), Windrichtung (Grad und Text), Böenstärke 1 s / 3 s, Böenrichtung¹ |
| **Temperatur / Wetter** | 95 | Temperatur, Luftdruck, Luftfeuchte, Sonnenstrahlung, Batteriespannung |
| **Boden** | 96 | Bodenfeuchte und -temperatur in bis zu 8 Schichten (Schicht 1 = oben, 5–8 standardmäßig deaktiviert), Batterie; Baumart und Einbaudatum als Attribute |
| **Regenschreiber** | 2 | Kippzähler (fortlaufend), Batteriespannung |
| **Wasserpegel** | 3 | Wasserstand (Rhein/Maxau, Alb/Ettlingen, Pfinz/Berghausen) |

\* Stand Dezember 2026 · ¹ standardmäßig deaktiviert

Jeder Typ hat zusätzlich einen Diagnose-Sensor **„Letzte Messung“**. Ist die letzte Messung älter als das eingestellte Höchstalter (Standard 2 Stunden), werden die Messwert-Sensoren als *nicht verfügbar* angezeigt, statt alte Werte weiter anzuzeigen. Offensichtlich ungültige Werte (z. B. `-327.68`) werden als *unbekannt* angezeigt.

<!-- ha-marketplace:exclude-start -->
## Installation

### Über den Marketplace (Home Assistant 2026.11 und neuer)

1. **Einstellungen → Marketplace** öffnen, oben rechts **⋮ → Benutzerdefinierte Repositories**
2. URL `https://github.com/SmileyTom/ha-karlsruhe-sensorcity`, Kategorie **Integration**
3. **Karlsruhe Sensor City** installieren und Home Assistant neu starten

Bei älteren Versionen funktioniert dasselbe über HACS.

### Manuell

Den Ordner `custom_components/karlsruhe_sensorcity` nach `config/custom_components/` kopieren und Home Assistant neu starten.

Mindestversion: Home Assistant 2025.10.
<!-- ha-marketplace:exclude-end -->

## Einrichtung

1. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Karlsruhe Sensor City**
2. Sensortyp wählen (z. B. *Wind*)
3. Station aus der Liste wählen. Angezeigt werden Name, Stadtteil, vorhandene Sensoren und die Entfernung zu deinem Zuhause, z. B. `154 - Zündhütle - Südtangente (Durlach) · Wind, Temperatur · 4,8 km`

Hat eine Station mehrere Sensoren (z. B. Wind **und** Temperatur), werden alle gemeinsam als ein Gerät eingerichtet. Bereits eingerichtete Sensoren erscheinen nicht mehr in der Liste.

### Nachträglich ändern

- **Neu konfigurieren** (⋮ am Eintrag): Sensoren einer Station hinzufügen oder entfernen
- **Optionen**: Abfrageintervall (5–60 min, Standard 10 min) und maximales Alter der Messwerte (1–72 h, Standard 2 h)

### Beispiel: Benachrichtigung bei starkem Wind

```yaml
triggers:
  - trigger: numeric_state
    entity_id: sensor.154_zundhutle_sudtangente_boenstarke_3_s
    above: 50
actions:
  - action: notify.notify
    data:
      message: "Starke Böen in Durlach: {{ trigger.to_state.state }} km/h"
```

Die tatsächliche Entitäts-ID findest du unter **Einstellungen → Entitäten**.

## Update von Version 1.x

Bestehende Einträge werden beim ersten Start automatisch übernommen, Entitäts-IDs und Verlauf bleiben erhalten. Zu beachten:

- **Version 1.x hat veraltete Werte angezeigt.** Die bisher genutzte Tabelle des Geoportals wird nur noch unregelmäßig aktualisiert (teils mehrere Tage nicht). Ab 2.0 liest die Integration die aktuellen Messungen (alle ~10 Minuten).
- **Windrichtung (Text)** liefert jetzt Zustände in Kleinbuchstaben (`no` statt `NO`), damit sie übersetzt werden können. Die Anzeige in der Oberfläche bleibt `NO`. Automationen, die auf den Text prüfen, bitte anpassen.
- **Windrichtung (Grad)** nutzt jetzt die Geräteklasse *Windrichtung* (Statistik als Winkel-Mittelwert). Home Assistant meldet dazu ggf. einmalig eine Reparatur für die Statistik.
- **Luftdruck** wird für neue Einträge in hPa angezeigt. Für bestehende Sensoren kann die Einheit in den Entitätseinstellungen auf hPa umgestellt werden.
- Wenn du bisher Wind und Temperatur derselben Station als zwei Einträge hattest, bleiben beide bestehen. Neue Sensoren einer bereits eingerichteten Station werden dem bestehenden Eintrag hinzugefügt.

## Datenquelle und Lizenz

- Daten: Stadt Karlsruhe, [Datenlizenz Deutschland – Namensnennung – Version 2.0](https://www.govdata.de/dl-de/by-2-0). Die Namensnennung ist an jedem Sensor als *Attribution* hinterlegt.
- Schnittstelle: ArcGIS FeatureServer `Sensordaten_NodeRED` (nur lesender Zugriff)
- Code: [MIT-Lizenz](LICENSE)

Dies ist kein offizielles Angebot der Stadt Karlsruhe.

## ☕ Unterstützen

Gefällt dir die Integration? [☕ Spendier mir einen Kaffee](https://buymeacoffee.com/smileytom)
