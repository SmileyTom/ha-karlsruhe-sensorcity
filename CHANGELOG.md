# Changelog

## 2.0.0 – 2026-12-03

### Fehlerbehebung
- **Veraltete Messwerte:** Die bisher genutzte Tabelle `Sensordaten_Update` des Geoportals wird nur noch sporadisch aktualisiert, teils tagelang nicht. Die Integration liest die aktuellen Messungen jetzt aus den Archiv-Tabellen (neue Werte etwa alle 10 Minuten).
- Ist die letzte Messung älter als das eingestellte Höchstalter, werden die Sensoren als *nicht verfügbar* angezeigt.
- Ungültige Werte des Geoportals (z. B. `-327.68`, `-5`) und unplausible Werte werden als *unbekannt* angezeigt.
- Sensorkennungen werden in Abfragen sicher maskiert.

### Neu
- Einrichtung über eine **Stationsliste** mit Stadtteil, vorhandenen Sensoren und Entfernung. Keine Nummer mehr eintippen.
- Eine Station = ein Gerät mit allen Sensoren (z. B. Wind und Temperatur).
- Neue Sensortypen: **Boden** (Feuchte und Temperatur je Schicht), **Regenschreiber**, **Wasserpegel**.
- Neue Sensoren: Letzte Messung, Batteriespannung, Böenrichtung (deaktiviert).
- **Neu konfigurieren** (Sensoren einer Station wählen) und **Optionen** (Abfrageintervall, Höchstalter).
- Diagnosedaten zum Herunterladen.
- Namensnennung der Datenquelle (DL-DE-BY-2.0) an jedem Sensor.
- Englische Übersetzung, Sensornamen übersetzbar.

### Geändert
- Windrichtung (Grad): Geräteklasse *Windrichtung*, Zustandsklasse *Winkel*.
- Windrichtung (Text): Auswahlwerte in Kleinbuchstaben (`no` statt `NO`, Anzeige unverändert).
- Luftdruck wird für neue Sensoren in hPa angezeigt.
- Technische Modernisierung: gemeinsame HTTP-Session, `runtime_data`, `UpdateFailedUnreachable` (HA 2026.12), max. 4 parallele Anfragen.
- Lizenz: MIT.

## 1.1.0
- Windrichtung als Text.

## 1.0.0
- Erste Version.
