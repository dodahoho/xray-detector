---
id: TASK-191
title: >-
  Rapport - Utvärdera detektionsprestanda med RF-DETR large mot RF-DETR large
  dvxray som basmodell
status: Done
assignee:
  - vibe
created_date: '2026-11-24T09:58:00Z'
updated_date: '2026-11-24T10:31:00Z'
labels:
  - report
  - evaluate
dependencies: []
references:
  - media/dvxray_test
documentation:
  - docs/rapporter/bildvariationer-rfdetr.md
priority: medium
type: docs
ordinal: 469000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Utvärdering enligt mallen i DRAFT-1: hur detektionsprestandan påverkas av vilken basmodell träningen utgår från.

### Frågan

Appens dataset är litet (26 bilder, 13 bildpar, 77 objekt, en klass). Frågan är om det lönar sig att utgå från en basmodell som redan är tränad på röntgenbilder, **RF-DETR large dvxray** (`models/checkpoint_best_total.pth`, 15 klasser), jämfört med den ursprungliga basmodellen **RF-DETR large** (COCO, 90 klasser) som inte tränats på röntgenbilder alls. Hur stor blir skillnaden i detektionsprestanda mellan de två tränade modellerna?

### Det som ska göras

* Träna appens aktuella dataset från båda basmodellerna med appens egna funktioner: samma epokantal, bildstorlek, batch, augmentation och seed, och appens standardinställning för överträningsvakten.
* Upprepa varje basmodell minst tre gånger, så skillnaden kan skiljas från träningens spridning.
* Utvärdera varje tränad modell mot en fast delmängd av appens dataset som aldrig ingår i träningen: mAP50-95, mAP50, per vy, falska detektioner per bild och recall vid driftströskeln.
* Räkna antal detektioner i de tränade modellerna på de oannoterade bilderna i `media/dvxray_test` (56 bilder, 28 bildpar), som modellerna inte sett i träningen: detektioner totalt och per bild, andel bilder med träff, medelkonfidens och fördelning över konfidenströsklar.
* En kontroll med överträningsvakten av, så slutsatsen inte bara speglar när vakten stoppade träningen.
* En markdown-rapport med summering, resonemang, tabeller och grafer, som avslutas med en rekommendation.

### Förutsättningar som påverkar jämförelsen

* Basmodellerna har olika klasshuvuden (15 röntgenklasser mot 90 COCO-klasser); träningen byter ut huvudet mot datasetets enda klass, så det är representationsinlärningen och inte klasslistan som jämförs.
* `media/dvxray_test` saknar annoteringar, så antalet detektioner mäter hur mycket modellen hittar, inte hur många som är rätt. Rapporten ska säga det och komplettera med en visuell kontroll.
* Bilderna i `media/dvxray_test` antas inte ingå i någon av basmodellernas träning; det går inte att verifiera i repot och ska stå som en förutsättning i rapporten.
* Användarens dataset och annoteringar får inte ändras. Träningen ska ske i en arbetskatalog utanför repot, som i TASK-160 och TASK-161.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Båda basmodellerna, RF-DETR large och RF-DETR large dvxray, är tränade på appens aktuella dataset med samma epokantal, bildstorlek, batch, augmentation och seed.
- [x] #2 Varje basmodell är tränad minst tre gånger, och spridningen mellan upprepningarna är redovisad.
- [x] #3 Varje tränad modell är utvärderad mot samma fasta delmängd av appens dataset som aldrig ingår i träningen, med mAP50-95, mAP50, mAP50-95 per vy, falska detektioner per bild och recall vid driftströskeln.
- [x] #4 Antalet detektioner på de oannoterade bilderna i media/dvxray_test är räknat för varje tränad modell: totalt, per bild, andel bilder med minst en detektion och medelkonfidens.
- [x] #5 Rapporten redovisar skillnaden mellan basmodellerna i mAP50-95, mAP50, per vy och i antal detektioner på media/dvxray_test, med spridningen inräknad.
- [x] #6 En kontroll med överträningsvakten av är genomförd, så slutsatsen inte bara speglar när vakten stoppade träningen.
- [x] #7 Varje körning redovisas med antal bildpar i train och val, antal epoker, om träningen stoppades av överträningsvakten och körtid.
- [x] #8 Rapporten ligger i en markdown-fil med summering, resonemang, tabeller och grafer, och avslutas med en rekommendation om vilken basmodell som är värd att använda vid ett litet dataset.
- [x] #9 Manuellt skapade bilder och annoteringar i applikationen är oförändrade efter utvärderingen; modeller som tränats för utvärderingen får vara borttagna.
- [x] #10 Rapporten säger vad antalet detektioner på oannoterade bilder kan och inte kan visa, och redovisar den visuella kontrollen.
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 Task description completed
- [x] #2 Code reviewed for quality, simplicity, and maintainability
- [x] #3 All tests pass
- [x] #4 Documentation updated
- [x] #5 Code committed
- [x] #6 Utvärdering genomförd enligt instruktion och sparad som en rapport i markdown-fil
<!-- DOD:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Skriptet `scripts/base_model_eval.py` (utanför applikationslogiken, som `scripts/variation_eval.py`) får `prepare`, `run` och `report`. `prepare` kopierar appens dataset till `~/.xray-detector/eval/task-178/`, delar det 80/20 per bildpar med appens `train_val_split` (seed 42) och håller `eval_fixed` utanför all träning.
2. `run` tränar två basmodeller, `rfdetr-large` (COCO) och `checkpoint_best_total.pth` (dvxray), med appens `export_rfdetr` och `train_task` i egen process: 100 epoker, imgsz 800, batch 8, appens standardaugmentation, tre frön (42, 43, 44) med överträningsvakten på. Kontroll: samma två basmodeller med vakten av och ett frön.
3. Varje tränad modell utvärderas med appens `evaluate_run` mot `eval_fixed` (mAP50-95, mAP50, per vy, driftströskel, recall, falska detektioner per bild) och med appens `evaluate_detections` mot `media/dvxray_test` vid trösklarna 0,25/0,4/0,5/0,7, så antal detektioner, andel bilder med träff och medelkonfidens räknas per modell.
4. `report` skriver `docs/rapporter/basmodell-rfdetr.md` med summering, metod, tabeller, grafer i `docs/rapporter/bilder/` och en visuell kontroll av detektionerna på `media/dvxray_test`, samt en rekommendation.
5. Verifiering: användarens dataset och annoteringar oförändrade, `uv run pytest -q -n auto`, `uv run ruff check .`, och att varje siffra i rapporten går att läsa ur `results.json`.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Genomförande:
- `scripts/base_model_eval.py` (prepare/run/control/report) använder appens `train_val_split`, `export_rfdetr`, `train_task`, `evaluate_run` och `evaluate_detections`. Användarens dataset kopieras till `~/.xray-detector/eval/task-178/` och rörs aldrig.
- Delningen gav 10 train-par (54 objekt) och 3 eval-par (23 objekt, bild-id 31, 32, 33, 34, 37, 38). RF-DETR-exporten delade träningsdelen i 16 train-, 2 val- och 2 test-bilder.
- 6 körningar med överträningsvakten på: `rfdetr-large` och `checkpoint_best_total.pth`, frö 42/43/44, 100 epoker som tak, imgsz 800, batch 8. Alla stoppades av vakten efter 24-38 epoker.
- Kontroll med vakten av: samma två basmodeller, frö 42, 100/100 epoker.

Verifiering:
- AC1-AC2: `results.json` har 3 körningar per bas med samma epoktak, imgsz, batch och fröuppsättning; spridningen står i rapportens tabell (0,037 för RF-DETR large och 0,033 för dvxray).
- AC3: varje körning har `map50_95`, `map50`, `views`, `false_positives_per_image`, `recall` och `operating_threshold` i `result.json`.
- AC4: `unseen.thresholds` har total, per_image, with_detection_share och mean_confidence vid 0,25/0,4/0,5/0,7 för varje körning.
- AC5: rapporten har tabeller och text för mAP50-95, mAP50, per vy och detektioner per tröskel, med sammanvägd standardavvikelse.
- AC6: `control.json` har två körningar med `guard: off` och 100/100 epoker; rapporten har avsnittet Kontroll med överträningsvakten av.
- AC7: rapportens körtabell har train/val i par och bilder, epoker, om vakten stoppade och körtid.
- AC8: `docs/rapporter/basmodell-rfdetr.md` med fyra grafer i `docs/rapporter/bilder/` och en avslutande rekommendation.
- AC9: användarens dataset är oförändrat: 26 bilder, 77 objekt, `updated` 2026-11-20T19:32:04, 26 labelfiler. Alla tränade modeller ligger i `~/.xray-detector/eval/task-178/`.
- AC10: rapporten har avsnittet Visuell kontroll med `basmodell-exempel.png` och en begränsning som säger vad antalet detektioner kan och inte kan visa.

Resultat: RF-DETR large når mAP50-95 0,353 ± 0,037 mot 0,270 ± 0,033 för RF-DETR large dvxray, alltså 0,083 till COCO-basens fördel. På `media/dvxray_test` hittar dvxray-modellerna 2,25 objekt per bild mot 1,99 vid 0,4 (inom spridningen) och 1,14 mot 0,51 vid 0,7. Kontrollen utan vakt ger samma rangordning: 0,295 mot 0,259.

Tester: `uv run pytest -q -n auto` gav 1064 passed, 1 skipped. `uv run ruff check .` går igenom.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Utvärderingen är genomförd och rapporten ligger i `docs/rapporter/basmodell-rfdetr.md` med grafer i `docs/rapporter/bilder/`. Skriptet som tog fram underlaget är `scripts/base_model_eval.py` (prepare/run/control/report) och använder appens egna moduler för delning, export, träning och utvärdering. Användarens dataset rördes aldrig: indata kopierades till `~/.xray-detector/eval/task-178/`.

Vad som gjordes: appens dataset (13 bildpar, 77 objekt) delades 80/20 per bildpar. Tio bildpar tränades från `rfdetr-large` (COCO) och från `models/checkpoint_best_total.pth` (dvxray), tre frön var, 100 epoker som tak, imgsz 800, batch 8 och appens standardaugmentation. Varje modell utvärderades mot de tre held-out-paren (23 objekt) och mot de 56 oannoterade bilderna i `media/dvxray_test` vid trösklarna 0,25/0,4/0,5/0,7. En kontroll med överträningsvakten av kördes med ett frö per bas.

Resultat: RF-DETR large når mAP50-95 0,353 ± 0,037 mot 0,270 ± 0,033 för RF-DETR large dvxray, alltså 0,083 (drygt 30 %) till COCO-basens fördel; skillnaden är 1,7 gånger den sammanvägda spridningen och gäller båda vyerna. På de oannoterade röntgenbilderna hittar dvxray-modellerna 2,25 objekt per bild mot 1,99 vid 0,4, en skillnad inom spridningen, men 1,14 mot 0,51 vid 0,7, alltså behåller de fler säkra träffar. Den visuella kontrollen visar att rutorna sitter på blixtlåsens löpare i båda modellerna. Kontrollen utan vakt ger samma rangordning (0,295 mot 0,259), så slutsatsen hänger inte på när vakten stoppade.

Slutsats: vid det här lilla datasetet lönar det sig inte att utgå från röntgenbasmodellen för appens egen klass; den behåller mer röntgenförmåga men lär sig den nya klassen sämre. Rekommendationen är att träna från RF-DETR large och lägga arbetet på fler annoterade bildpar.

Risker och uppföljning: utvärderingsuppsättningen är 6 bilder och 23 objekt, så enskilda objekt flyttar mAP. `media/dvxray_test` saknar facit, så antalet detektioner mäter mängd och konfidens, inte träffsäkerhet. Att bilderna inte ingick i dvxray-vikternas träning går inte att verifiera i repot och står som förutsättning i rapporten.

Verifiering: `uv run pytest -q -n auto` gav 1064 passed, 1 skipped. `uv run ruff check .` går igenom. Användarens dataset är oförändrat (26 bilder, 77 objekt, samma `updated`-tidsstämpel).
<!-- SECTION:FINAL_SUMMARY:END -->
