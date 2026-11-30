---
type: C4 Component
title: Inställningsdelar och knapp per vy
status: stable
groma:
  id: settings-dialog
  parent: gui-app
  code:
    - scanner: python
      file: xray_detector/ui/settings_dialog.py
  group: Användargränssnitt
description: Sektionerna, dialogen och knappen som öppnar en vys egna inställningar.
---

settings_button() bygger knappen Inställningar (Alt+I) med ett kugghjul framför texten. En vy utan egna inställningar får en avstängd knapp på samma plats, så placeringen är densamma oavsett flik. SettingsDialog visar vyens sektioner modalt med en Stäng-knapp; ändringarna skrivs direkt till QSettings. Vyinställningarna är träningsschemat (nattfönster och inaktivitet), datasetvyns åtgärder (utöka, återställ, exportera, importera och rensa klasslistan) och detektionsvyns modellval med tröskel, klassfilter, klassmärke och detektionsyta; sort_order() läser datasetvyns sorteringsval, som nu står i vyns rad, med nyast först som default. BadgeSection ställer in märkets fördröjning (visa efter, dölj efter) och trögheten i platsbyten (byt plats efter), sparade under detection/badge_show_frames, detection/badge_hide_frames och detection/badge_swap_frames, och ändringarna slår igenom på båda videofönstren utan att dialogen stängs. DetectionModelSection lånar detektionsvyns modellväljare, Hantera modeller-knapp och tröskelfält medan dialogen är öppen, och DatasetActionSection lånar datasetvyns åtgärdsknappar på samma sätt; after_close tar tillbaka dem när dialogen stängs, så fälten och knapparna finns kvar mellan gångerna. Samma dialog används av detektionsvyns Hantera modeller, som visar ModelSection.

## Relationships

| Source | Target | Description | Technology |
| --- | --- | --- | --- |
| [xray_detector/ui/settings_dialog.py](../../../../../../xray_detector/ui/settings_dialog.py) | [xray_detector/ui/theme.py](../../../../../../xray_detector/ui/theme.py) | Applicerar valt tema | funktionsanrop |
| [xray_detector/ui/settings_dialog.py](../../../../../../xray_detector/ui/settings_dialog.py) | [xray_detector/ui/shortcuts.py](../../../../../../xray_detector/ui/shortcuts.py) | Bygger mnemonik för knappen | funktionsanrop |
| [xray_detector/ui/settings_dialog.py](../../../../../../xray_detector/ui/settings_dialog.py) | [xray_detector/ui/badge.py](../../../../../../xray_detector/ui/badge.py) | Läser och sparar märkets inställningar | direkt anrop |
| [xray_detector/ui/settings_view.py](../../../../../../xray_detector/ui/settings_view.py) | [xray_detector/ui/settings_dialog.py](../../../../../../xray_detector/ui/settings_dialog.py) | Visar globala inställningar | Qt-widget |
| [xray_detector/ui/settings_view.py](../../../../../../xray_detector/ui/settings_view.py) | [xray_detector/ui/model_settings.py](../../../../../../xray_detector/ui/model_settings.py) | Visar modellistan | Qt-widget |
