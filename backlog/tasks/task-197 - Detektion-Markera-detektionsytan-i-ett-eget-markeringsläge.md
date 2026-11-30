---
id: TASK-197
title: Detektion - Markera detektionsytan i ett eget markeringsläge
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-30T07:37:00Z'
updated_date: '2026-11-30T07:52:00Z'
labels: []
dependencies: []
references:
  - xray_detector/ui/stream_panel.py
  - xray_detector/ui/detection_view.py
  - xray_detector/ui/settings_dialog.py
  - tests/test_detection_region.py
  - docs/beteende.md
priority: medium
type: feature
ordinal: 486000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
TASK-195 gjorde detektionsytan flyttbar och storleksändringsbar direkt i videobilden, men lade alla reglage i den vanliga detektionsvyn: ett drag i bilden flyttar ytan även när man bara tittar på videon, och en ritad rektangel lämnar markeringsläget direkt och öppnar inställningarna igen. Det gör att ytan kan ändras av misstag under vanlig övervakning och att den inte går att finjustera i lugn och ro efter att den ritats. Markeringen ska i stället vara en egen session som startas från inställningarna och avslutas med en knapp, och den vanliga detektionsvyn ska bara visa ytan, inte ändra den. Samtidigt ska texterna i dialogen kalla källorna videokällor i stället för bildkällor.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Knappen Markera i videokälla (tidigare Rita i bilden) stänger dialogen och sätter videokällan i markeringsläge, där en ny rektangel kan ritas, flyttas med ett drag inuti den och storleksändras med handtagen
- [x] #2 Knappen Spara markering syns bara i markeringsläget och stänger det, varefter inställningarna öppnas igen med de nya värdena
- [x] #3 En ritad eller ändrad rektangel lämnar inte markeringsläget, så flera justeringar kan göras innan markeringen sparas
- [x] #4 Med Samma yta för båda videokällorna ikryssad kopieras ändringar från den ena videokällan till den andra; utan kryssrutan ändras varje videokälla för sig
- [x] #5 I den vanliga detektionsvyn går ytan inte att flytta eller storleksändra och den ritas som en fast ram utan handtag
- [x] #6 Texterna i inställningsdialogen säger videokälla: Samma yta för båda videokällorna, Båda källorna, Vänster, Höger och Ingen videokälla vald
- [x] #7 Enhetstester verifierar markeringsläget, Spara markering, den delade respektive separata kopieringen, den låsta vyn och de nya texterna
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 Task description completed
- [x] #2 Code reviewed for quality, simplicity, and maintainability
- [x] #3 All tests pass
- [x] #4 Documentation updated
- [x] #5 Code committed
<!-- DOD:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. VideoDisplay: mushantering bara i markeringsläget. Där ritar ett drag utanför ytan en ny rektangel, ett drag inuti flyttar och handtagen ändrar storlek; utanför läget ändras ingenting och handtagen ritas inte.
2. StreamPanel: egen knapp Spara markering i panelens rad, synlig bara i markeringsläget, plus signalen save_marking_requested. En ritad yta lämnar inte längre läget.
3. DetectionView: Markera i videokälla startar läget, Spara markering stänger det och öppnar inställningarna igen. Den delade ytan kopieras som förut.
4. SettingsDialog: knapptexten Markera i videokälla, texterna Båda källorna, Vänster, Höger, Samma yta för båda videokällorna och Ingen videokälla vald.
5. Tester för det nya flödet, den låsta vyn, delad och separat kopiering samt texterna.
6. Dokumentation i docs/beteende.md.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Markeringsläget är nu en egen session. VideoDisplay ändrar bara ytan när _marking är på: ett tryck på ett handtag ger MODE_RESIZE, ett tryck inuti ytan MODE_MOVE och ett tryck utanför ytan MODE_DRAW. I den vanliga detektionsvyn går mushanteringen till basklassen, så inget drag kan ändra ytan, och handtagen ritas bara i markeringsläget; annars är ytan ett fast streck med bilden utanför dämpad. StreamPanel har knappen Spara markering (primär, dold som standard) i radens vänstra del efter maximera-knappen, signalen save_marking_requested och metoderna start_region_marking/stop_region_marking/is_marking_region. Knappen stänger läget själv och signalerar till vyn, som öppnar inställningarna igen med QTimer.singleShot(0, settings_button.click); panelen fungerar därmed även utan vyn. En ritad eller ändrad yta sparas direkt men lämnar inte läget. Läget stängs också när bilden försvinner (paus, källan tappad, ingen källa) och när inställningarna öppnas, via before_open. Därmed är _pending_pick borta ur DetectionView. Texterna: S_MARK_REGION = Markera i videokälla, SHARED_REGION_LABEL = Samma yta för båda videokällorna, titlarna Båda källorna/Vänster/Höger, hinten Ingen videokälla vald, och docs/beteende.md beskriver flödet. Verifierat med 57 tester i tests/test_detection_region.py (13 nya: normal vy ändrar inget, pekaren i normal vy, knappen syns bara i läget, rita utanför ytan, delad respektive separat kopiering, Spara markering öppnar dialogen, texterna), hela sviten 1223 passed, 1 skipped, ruff check, samt en manuell körning med QTest i hela kedjan: markera -> rita (12,12,20,16 som kopierades till höger) -> flytta (16,16,20,16 i båda) -> Spara markering (läget av, knappen borta, dialogen öppnad) -> drag i vanlig vy ändrade inget. Skärmbilder bekräftar åtta handtag i läget och enbart fast ram utanför.

Oberoende granskning av flödet gav ett fel: var en panel maximerad låg den andra panelens Spara markering i en rad som inte syns, och gick det fortfarande att välja den dolda videokällan i inställningarna hamnade man i markeringsläget utan synlig väg ut. Rättning: _pick_region kallar panels.restore() när den valda panelen är explicit gömd (panel.isHidden()), så båda källorna syns och knappen går att nå; är panelen redan synlig rörs layouten inte, så en maximerad vy ligger kvar. Två nya tester: test_marking_a_hidden_video_source_shows_both_again och test_marking_a_maximized_video_source_keeps_it_maximized; båda faller om villkoret respektive restore() tas bort. Granskaren verifierade också invarianten "synlig panel i markeringsläge ⇒ knappen syns" med 120 slumpade handlingar, att en misslyckad markering (panel utan bild) inte rör en maximerad layout, och att bildrektangeln blir rätt efter restore(). Slutläge: 59 tester i tests/test_detection_region.py (15 nya), hela sviten 1225 passed, 1 skipped, ruff check rent. Kvar: ett upplösningsbyte mitt i ett drag låter förhandsvisningen hoppa en gång, eftersom dragläget behåller sin förskjutning; resultatet klipps fortfarande mot bilden.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Detektionsytan markeras nu i en egen session i stället för direkt i den vanliga detektionsvyn. Knappen Markera i videokälla (tidigare Rita i bilden) stänger dialogen och sätter videokällan i markeringsläge, där ett drag utanför ytan ritar en ny rektangel, ett drag inuti ytan flyttar den och handtagen i hörn och kanter ändrar storlek. En ritad eller ändrad rektangel stannar i läget, så ytan kan justeras i flera steg innan Spara markering, som syns i videofönstrets rad så länge läget är på, stänger det och tar tillbaka inställningarna med de nya värdena ifyllda. Med Samma yta för båda videokällorna ikryssad kopieras varje ändring till den andra videokällan, annars ändras bara den egna. Utanför läget ritas ytan som ett fast streck utan handtag och går inte att flytta eller storleksändra, så ett drag i den vanliga detektionsvyn aldrig ändrar något. En videokälla som göms av en maximering visas igen när man markerar i den, så Spara markering går att nå. Texterna i dialogen säger videokälla: Markera i videokälla, Samma yta för båda videokällorna, Båda källorna, Vänster, Höger och Ingen videokälla vald; dokumentationen beskriver det nya flödet. Verifierat med 59 tester i tests/test_detection_region.py (15 nya, som faller om respektive beteende tas bort), hela sviten 1225 passed, 1 skipped, ruff check, en manuell QTest-körning av hela kedjan markera -> rita -> flytta -> Spara markering -> låst vy, skärmbilder av båda lägena, och en oberoende granskning som hittade ett fel (maximerad panel) som rättats och verifierats. Kvarvarande risk: ett upplösningsbyte mitt i ett drag låter förhandsvisningen hoppa en gång, eftersom dragläget behåller sin förskjutning; resultatet klipps fortfarande mot bilden.
<!-- SECTION:FINAL_SUMMARY:END -->
