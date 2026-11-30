---
id: TASK-199
title: >-
  Växla mellan avancerat och enkelt läge med kommando Ctrl+T I C via
  tangentbordet
status: In Progress
assignee:
  - '@vibe'
created_date: '2026-11-30T09:15:00Z'
updated_date: '2026-11-30T10:40:00Z'
labels: []
dependencies: []
ordinal: 828000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Jag tänker mig att applikationen behöver ha två olika lägen:

1. Enkelt läge (default) - visar Detektion, Annotering, Dataset (ej flik Träning). Dessutom ska enkelt läge i vy Detektion dölja Enhet (GPU/CPU) samt resursanvändning av GPU, CPU, VRAM och RAM som finns i knappraden ovanför videokällorna och även dölja aktuell FPS i respektive videokälla
2. Avancerat läge - Visar allt innehåll i applikationen

Växling mellan enkelt och avancerat läge kan göras med Ctrl intryckt och knapparna T I C trycks in efter varandra som om man skulle skriva TIC med Ctrl-knappen intryckt
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Enkelt läge är standard: flikarna Detektion, Annotation och Dataset syns, fliken Träning är dold, och detektionsvyn visar varken enhetsraden, resursstaplarna eller videokällornas fps
- [x] #2 Avancerat läge visar allt innehåll: fliken Träning, enhetsraden, resursstaplarna och fps-raden i båda videokällorna
- [x] #3 Ctrl intryckt med T, I och C i följd växlar mellan lägena; en annan tangent, ett släpp av Ctrl eller fel ordning börjar om sekvensen
- [x] #4 Läget sparas och återställs vid nästa start
- [x] #5 Enhetstester verifierar sekvensen, båda lägenas innehåll, det sparade valet och att det globala händelsefiltret tas bort vid avslut
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 Task description completed
- [x] #2 Code reviewed for quality, simplicity, and maintainability
- [x] #3 All tests pass
- [x] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Ny modul xray_detector/ui/app_mode.py: load_advanced/save_advanced för nyckeln ui/advanced (enkelt läge är standard) samt ModeSequence, ett globalt händelsefilter som fångar Ctrl+T, Ctrl+I, Ctrl+C i följd och signalerar när sekvensen är komplett. En annan tangent, släppt Ctrl eller fel ordning börjar om sekvensen; auto-repeat ignoreras.
2. MainWindow: set_advanced_mode sparar valet och slår igenom i flikraden (fliken Träning dold i enkelt läge) och i detektionsvyn; _toggle_mode kopplas till sekvensen och statusraden säger vilket läge som gäller. Läget läses vid start och händelsefiltret tas bort i closeEvent.
3. DetectionView.set_advanced_mode döljer enhetsraden, resursstaplarna och fps-raden och stoppar resursmätningen i enkelt läge; StreamPanel.set_show_fps döljer panelens fps.
4. Tester i tests/test_app_mode.py: sekvensen (rätt ordning, fel tangent, släppt Ctrl, auto-repeat), detektionsvyns och strömpanelens innehåll i båda lägena, huvudfönstrets startläge, växlingen via tangenterna, sparat val och borttaget filter. Genvägstesterna som hör till träningsvyn sätts i avancerat läge.
5. Dokumentation i docs/beteende.md: enkelt och avancerat läge under Lägen och genvägen i tangentbordstabellen.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Läget ligger i den nya modulen xray_detector/ui/app_mode.py: load_advanced/save_advanced för nyckeln ui/advanced (enkelt läge är standard) och ModeSequence, ett händelsefilter på QApplication som fångar Ctrl+T, Ctrl+I, Ctrl+C i följd. Filtret sattes på applikationen i stället för en QShortcut med tre tangenter: en sådan genväg utlöses inte när fokus ligger i ett fält som tar över Ctrl+C (siffer- och textfält), och filtret svarar alltid False, så tangenterna går vidare till widgeten med fokus som förut. MainWindow.set_advanced_mode sparar valet och slår igenom i flikraden (tabs.setTabVisible för fliken Träning) och i DetectionView.set_advanced_mode, som döljer enhetsraden, de fyra resursstaplarna och fps-raden i båda panelerna (StreamPanel.set_show_fps) samt stoppar resurstimern, eftersom staplarna inte syns. Statusraden säger vilket läge som slogs på. Läget läses i __init__ och filtret tas bort i closeEvent efter de tidiga returerna, så en avbruten stängning behåller det.

Ett fel som den manuella körningen avslöjade och testerna missade: Qt levererar samma tangenttryck en gång per widget som händelsen propagerar genom (QTabBar -> QTabWidget -> QMainWindow), så sekvensen nollställdes av sin egen andra leverans och fungerade bara när händelsen skickades direkt till fönstret. Filtret minns nu förra trycket och räknar ett tryck i följd en gång, medan minnet nollas när tangenten släpps. Utan nollningen svaldes en riktig andra tryckning av samma tangent, som ett extra I, och då började sekvensen inte om; det hittade granskningen.

Verifierat med 19 tester i den nya filen tests/test_app_mode.py (rätt ordning, fel ordning, utan Ctrl, släppt Ctrl, Ctrl+Shift, auto-repeat, en leverans per widget, upprepat I, sparat val, detektionsvyns båda lägen, panelens fps, fönstrets startläge, växling via tangenterna, växling med fokus i ett sifferfält, sparat val vid nästa start, filtret borttaget vid stängning och filtret kvar vid avbruten stängning), hela sviten 1260 passed, 1 skipped och ruff check. Två mutationer prövade: att ta bort nollningen vid släpp respektive att flytta removeEventFilter till closeEvent första rad fäller var sitt test. Den manuella körningen av det riktiga fönstret med press+släpp-par genom widgeten med fokus gav: start i enkelt läge (flikar [T,T,T,F], enhet/stapel/fps dolda, resurstimern stoppad), Ctrl+T I C -> avancerat (allt synligt), växling med fokus i epochs_spin, växling från fliken Träning (Qt flyttar till Dataset, ingen tom sida), och ingen växling för fel ordning eller T,I,I,C. Skärmbilder av båda lägena och av en videofil i vänster panel: 11,1 fps dolt i enkelt läge, 29,0 fps synligt i avancerat. Oberoende granskning i två omgångar gav två rättelser och inget blockerande kvar; kvar som accepterat kantfall står att en tangenttryckning under worker.wait_for_finish() i vägen träning pågår -> avbryt och avsluta fortfarande kan växla läget, vilket bara skriver det val användaren själv bad om medan fönstret rivs.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Appen har nu två lägen. Enkelt läge är standard och visar flikarna Detektion, Annotation och Dataset; fliken Träning, detektionsvyns enhetsrad (GPU/CPU), staplarna för GPU-, VRAM-, CPU- och RAM-användning och videokällornas fps-rad hör till avancerat läge, som visar allt. Läget växlas genom att hålla Ctrl intryckt och trycka T, I och C i följd, sparas i ui/advanced och återställs vid nästa start; statusraden säger vilket läge som slogs på. Resurserna mäts inte i enkelt läge, eftersom staplarna inte syns.

Sekvensen fångas av ett händelsefilter på applikationen (xray_detector/ui/app_mode.py) i stället för en QShortcut med tre tangenter: en sådan genväg utlöses inte när fokus ligger i ett siffer- eller textfält, där Ctrl+C betyder kopiera. Filtret släpper alltid tangenterna vidare, och sekvensen börjar om när en tangent kommer i fel ordning eller Ctrl släpps, så ett halvt kommando aldrig växlar läget senare. Filtret tas bort när fönstret stängs men behålls om stängningen avbryts.

Verifierat med 19 tester i tests/test_app_mode.py, hela sviten 1260 passed, 1 skipped, ruff check, en manuell körning av det riktiga fönstret (start i enkelt läge, växling med tangenterna, växling med fokus i epochs_spin och från fliken Träning, ingen växling för fel ordning eller T,I,I,C) och skärmbilder av båda lägena samt av en videofil där fps-raden är dold respektive synlig. Två fel rättades efter granskning: Qt levererar samma tangenttryck en gång per widget, vilket nollställde sekvensen i det riktiga fönstret, och minnet av förra trycket svalde en riktig upprepad tangent så att fel ordning inte började om. Båda har regressionstester som faller om rättelsen tas bort. Kvar som accepterat kantfall: en tangenttryckning under väntan på att en avbruten träning ska avslutas kan fortfarande växla läget medan fönstret rivs.
<!-- SECTION:FINAL_SUMMARY:END -->
