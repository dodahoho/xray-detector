---
id: TASK-201
title: Växla läge med Ctrl+Alt+T I C och via högerklick på flikraden
status: In Progress
assignee:
  - '@vibe'
created_date: '2026-11-30T11:38:00Z'
updated_date: '2026-11-30T12:20:00Z'
labels: []
dependencies: []
references:
  - xray_detector/ui/app_mode.py
  - xray_detector/ui/main_window.py
  - tests/test_app_mode.py
  - docs/beteende.md
priority: high
type: feature
ordinal: 830000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
TASK-199 gav två lägen som växlas genom att hålla Ctrl och trycka T, I, C, men vägen fungerar inte när datorn fjärrstyrs från en webbläsare: webbläsaren tar Ctrl+T innan fjärrsessionen ser tangenten, så appen får aldrig första trycket. Läget ska därför också gå att växla med Ctrl+Alt intryckt och T, I, C i följd, eftersom Ctrl+Alt+T inte är reserverat i webbläsare, och med musen via en kontextmeny på flikraden så en fjärrsession utan fungerande tangentkombination kan växla ändå.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Ctrl+Alt intryckt med T, I och C i följd växlar läge som Ctrl+T, I, C, och modifierarna får skilja mellan tangenterna (Ctrl+Alt+T, Ctrl+I, Ctrl+C växlar också)
- [x] #2 Shift eller Meta tillsammans med Ctrl eller Ctrl+Alt räknas inte, och en tangent i fel ordning eller ett släpp av Ctrl börjar fortfarande om sekvensen
- [x] #3 Ett högerklick på flikraden öppnar en kontextmeny med en kryssruta för avancerat läge, som visar gällande läge och växlar det vid klick
- [x] #4 Enhetstester verifierar båda vägarna och att Shift eller Meta inte räknas
- [x] #5 docs/beteende.md beskriver Ctrl+Alt-vägen, kontextmenyn och varför de finns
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
1. app_mode.py: släpp igenom Ctrl eller Ctrl+Alt på varje tangent i sekvensen (Shift och Meta diskvalificerar fortfarande), så Ctrl+Alt+T, I, C växlar även när webbläsaren tar Ctrl+T. Modifierarna får skilja mellan tangenterna.
2. main_window.py: CustomContextMenu på flikraden med en egen meny (~_tab_menu) som har en kryssruta för avancerat läge; klick växlar via set_advanced_mode så läget sparas och statusraden säger det.
3. Tester i tests/test_app_mode.py: Ctrl+Alt i följd, blandade modifierare, Ctrl+Alt+Shift och Ctrl+Meta räknas inte, fönsterväxling med Ctrl+Alt, kontextmenyns kryssruta och växlingen via menyn.
4. docs/beteende.md: Ctrl+Alt-vägen och högerklicket i avsnittet om lägena och i tangentbordstabellen.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Ctrl+Alt-vägen: _mode_modifiers i app_mode.py godkänner Ctrl eller Ctrl+Alt och avvisar Shift och Meta, och modifierarna får skilja mellan tangenterna, så Ctrl+Alt+T, Ctrl+I, Ctrl+C också växlar. Dedupliceringen håller med Alt: T, I och C som Qt levererar tre gånger var ger fortfarande en växling. Ctrl+Alt krockar inte med appens Alt-mnemonik: i ett riktigt fönster byter Ctrl+Alt+T inte till fliken Träning, Ctrl+Alt+I öppnar ingen inställningsdialog och Ctrl+Alt+O rör inte detektionen, eftersom Qt bara tänder mnemoniken när Alt hålls utan Ctrl.

Kontextmenyn: flikraden har CustomContextMenu, och signalen går till _show_tab_menu som bygger menyn i _tab_menu med en kryssbar posten &Avancerat läge kopplad till set_advanced_mode. Posten speglar gällande läge och växlar det vid klick, så statusraden säger det och valet sparas som förut. Menyn frigörs med deleteLater efter exec: före rättelsen låg en QMenu kvar som barn till fönstret per högerklick, efter rättelsen är det noll kvar efter fem klick (mätt med findChildren(QMenu)).

Verifierat med 26 tester i tests/test_app_mode.py (7 nya: Ctrl+Alt i följd, blandade modifierare, Ctrl+Alt+Shift, Ctrl+Meta, Ctrl+Alt i fönstret, menyns post och växling, och kopplingen signal -> meny -> stängning med rätt skärmpunkt), hela sviten 1267 passed, 1 skipped och ruff check. Två mutationer prövade: att skicka den lokala punkten i stället för skärmpunkten fäller positionstestet, och en menytext utan mnemonik fäller texttestet. Den manuella körningen skickade ett riktigt QContextMenuEvent till flikraden, klickade posten via menyn och visade att läget växlades med statusraden, samt skärmbilder av menyn okryssad och ikryssad i mörkt tema.

Ett par saker som kostade tid: QMenu.exec går inte att patcha från Python (testet kraschade eller hängde), så kopplingen prövas med en menystub och patchad _tab_menu i stället; och flikraden har samma origo som fönstret, så positionstestet flyttar fönstret först för att kunna skilja lokal punkt från skärmpunkt. Kvar som kant: en extra tryckning av Alt mitt i sekvensen räknas som fel tangent och börjar om, medan det att bara släppa Alt går bra.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Läget går nu att växla på tre sätt: Ctrl+T, I, C som förut, Ctrl+Alt+T, I, C för en fjärrstyrd dator som visas i en webbläsare (där webbläsaren tar Ctrl+T innan sessionen ser tangenten, medan Ctrl+Alt+T når fram), och med ett högerklick på flikraden där menyn har kryssrutan Avancerat läge. Alla tre går genom set_advanced_mode, så valet sparas i ui/advanced och statusraden säger vilket läge som slogs på.

Ctrl får alltså hållas med eller utan Alt, och modifierarna får skilja mellan tangenterna; Shift och Meta hör fortfarande inte till sekvensen, och en tangent i fel ordning eller ett släpp av Ctrl börjar om den. Ctrl+Alt stör inte appens Alt-mnemonik, eftersom Qt bara tänder den när Alt hålls utan Ctrl. Menyn skapas per högerklick och frigörs efteråt, så inget ligger kvar i fönstret.

Verifierat med 26 tester i tests/test_app_mode.py (7 nya), hela sviten 1267 passed, 1 skipped, ruff check, mutationer som fäller både positions- och textkontrollen, en manuell körning med ett riktigt kontextmeny-event på flikraden där posten växlade läget, och skärmbilder av menyn okryssad och ikryssad i mörkt tema. Kvar som kant: en extra tryckning av Alt mitt i sekvensen räknas som fel tangent och börjar om.
<!-- SECTION:FINAL_SUMMARY:END -->
