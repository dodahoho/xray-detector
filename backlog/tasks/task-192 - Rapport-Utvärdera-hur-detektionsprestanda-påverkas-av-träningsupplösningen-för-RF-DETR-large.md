---
id: TASK-192
title: >-
  Rapport - Utvärdera hur detektionsprestanda påverkas av träningsupplösningen
  för RF-DETR large
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-24T12:20:00Z'
updated_date: '2026-11-24T12:49:00Z'
labels:
  - report
  - evaluate
dependencies: []
references:
  - media/dvxray_test
  - docs/rapporter/basmodell-rfdetr.md
  - scripts/base_model_eval.py
documentation:
  - docs/rapporter/upplosning-rfdetr.md
priority: medium
type: docs
ordinal: 470000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Utvärdering enligt mallen i DRAFT-1: hur detektionsprestandan påverkas av vilken upplösning RF-DETR large tränas med.

### Frågan

Appens dataset består av 26 bilder i 1280x720 (13 bildpar, 77 objekt, en klass). RF-DETR large är publicerad med upplösning 704, medan träningsvyn föreslår datasetets egen upplösning (1280) när användaren inte valt något. Frågan är hur stor skillnaden i detektionsprestanda blir när samma dataset tränas med upplösning 1280, 800, 704 och 640, och vilken upplösning som i så fall är värd att använda.

### Det som ska göras

* Träna appens aktuella dataset från RF-DETR large med appens egna funktioner vid upplösningarna 1280, 800, 704 och 640: samma epokantal, batch, augmentation och seed, och appens standardinställning för överträningsvakten.
* Upprepa varje upplösning minst tre gånger, så skillnaden kan skiljas från träningens spridning.
* Utvärdera varje tränad modell mot en fast delmängd av appens dataset som aldrig ingår i träningen: mAP50-95, mAP50, per vy, falska detektioner per bild och recall vid driftströskeln.
* Räkna antal detektioner i de tränade modellerna på de oannoterade bilderna i `media/dvxray_test` (56 bilder, 28 bildpar), som modellerna inte sett i träningen: detektioner totalt och per bild, andel bilder med träff, medelkonfidens och fördelning över konfidenströsklar.
* Redovisa körtid och högsta VRAM-användning per upplösning, eftersom upplösningen är den parameter som kostar mest.
* Svara på vilken upplösning appen använder vid detektion med RF-DETR respektive YOLO, och vad det betyder för tolkningen av resultatet.
* En markdown-rapport med summering, resonemang, tabeller och grafer, som avslutas med en rekommendation.

### Förutsättningar som påverkar jämförelsen

* RF-DETR kräver en upplösning delbar med 32, så alla fyra värdena går att använda som de är.
* Batchen måste vara lika i alla körningar för att jämförelsen ska gälla upplösningen. 1280 kräver mer VRAM än 704, så batchen sätts till det högsta värde som ryms vid 1280 på ett 16 GB-kort.
* Upplösningen ändrar modellens positionskodningar, så varje upplösning ger en egen arkitektur snarare än samma modell med olika indata.
* `media/dvxray_test` saknar annoteringar, så antalet detektioner mäter hur mycket modellen hittar, inte hur många som är rätt. Rapporten ska säga det och komplettera med en visuell kontroll.
* Användarens dataset och annoteringar får inte ändras. Träningen ska ske i en arbetskatalog utanför repot, som i TASK-160, TASK-161 och TASK-178.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 RF-DETR large är tränad på appens aktuella dataset vid upplösningarna 1280, 800, 704 och 640 med samma epokantal, batch, augmentation och seed.
- [x] #2 Varje upplösning är tränad minst tre gånger, och spridningen mellan upprepningarna är redovisad.
- [x] #3 Varje tränad modell är utvärderad mot samma fasta delmängd av appens dataset som aldrig ingår i träningen, med mAP50-95, mAP50, mAP50-95 per vy, falska detektioner per bild och recall vid driftströskeln.
- [x] #4 Antalet detektioner på de oannoterade bilderna i media/dvxray_test är räknat för varje tränad modell: totalt, per bild, andel bilder med minst en detektion och medelkonfidens.
- [x] #5 Rapporten redovisar skillnaden mellan upplösningarna i mAP50-95, mAP50, per vy och i antal detektioner på media/dvxray_test, med spridningen inräknad.
- [x] #6 Körtid och högsta VRAM-användning per upplösning är redovisade.
- [x] #7 Rapporten redovisar vilken upplösning appen använder vid detektion med RF-DETR respektive YOLO, med källhänvisning till koden.
- [x] #8 Varje körning redovisas med antal bildpar i train och val, antal epoker, om träningen stoppades av överträningsvakten och körtid.
- [x] #9 Rapporten ligger i en markdown-fil med summering, resonemang, tabeller och grafer, och avslutas med en rekommendation om vilken upplösning som är värd att använda vid ett litet dataset.
- [x] #10 Manuellt skapade bilder och annoteringar i applikationen är oförändrade efter utvärderingen; modeller som tränats för utvärderingen får vara borttagna.
- [x] #11 Rapporten säger vad antalet detektioner på oannoterade bilder kan och inte kan visa, och redovisar den visuella kontrollen.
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
1. Skriptet `scripts/resolution_eval.py` (utanför applikationslogiken, som `scripts/base_model_eval.py`) får `prepare`, `run` och `report`. `prepare` kopierar appens dataset till `~/.xray-detector/eval/task-179/`, delar det 80/20 per bildpar med appens `train_val_split` (seed 42) och håller `eval_fixed` utanför all träning.
2. En probe mäter högsta VRAM vid upplösning 1280, så batchen blir den högsta som ryms på 16 GB och lika i alla fyra körningarna.
3. `run` tränar RF-DETR large (`rfdetr-large`) vid upplösning 1280, 800, 704 och 640 med appens `export_rfdetr` och `train_task` i egen process: 100 epoker som tak, appens standardaugmentation och överträningsvakten på, tre frön (42, 43, 44). VRAM pollas med `nvidia-smi` under varje körning.
4. Varje tränad modell utvärderas med appens `evaluate_run` mot `eval_fixed` (mAP50-95, mAP50, per vy, driftströskel, recall, falska detektioner per bild) och med appens `evaluate_detections` mot `media/dvxray_test` vid trösklarna 0,25/0,4/0,5/0,7.
5. `report` skriver `docs/rapporter/upplosning-rfdetr.md` med summering, metod, tabeller, grafer i `docs/rapporter/bilder/`, en visuell kontroll och en rekommendation, samt avsnittet om vilken upplösning appen använder vid detektion med RF-DETR respektive YOLO.
6. Verifiering: användarens dataset och annoteringar oförändrade, `uv run pytest -q -n auto`, `uv run ruff check .`, och att varje siffra i rapporten går att läsa ur `results.json`.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Genomförande:
- `scripts/resolution_eval.py` (prepare/run/report) använder appens `train_val_split`, `export_rfdetr`, `train_task`, `evaluate_run` och `evaluate_detections`. Användarens dataset kopieras till `~/.xray-detector/eval/task-179/` och rörs aldrig.
- Delningen gav 10 train-par (54 objekt) och 3 eval-par (23 objekt). RF-DETR-exporten delade träningsdelen i 16 train-, 2 val- och 2 test-bilder.
- En probe visade att upplösning 1280 med batch 4 toppar på 14960 MiB av 16303 MiB. Batch 8 hade inte rymts, så batchen sattes till 4 och är lika i alla tolv körningarna.
- 12 körningar: 1280, 800, 704 och 640, frö 42/43/44, 100 epoker som tak, appens standardaugmentation och överträningsvakten på. Alla stoppades av vakten efter 24-29 epoker.
- VRAM mättes utifrån med `nvidia-smi` varannan halvsekund, eftersom träningen kör i en egen process.

Verifiering:
- AC1: `results.json` har tolv körningar med `epochs` 100, `batch` 4 och frö 42/43/44 för alla fyra upplösningarna, alla från `rfdetr-large` med appens standardaugmentation.
- AC2: tre körningar per upplösning; spridningen står i rapportens tabell (0,073 för 1280, 0,042 för 800, 0,036 för 704 och 0,105 för 640).
- AC3: varje körning har `map50_95`, `map50`, `views`, `false_positives_per_image`, `recall` och `operating_threshold` i `result.json`.
- AC4: `unseen.thresholds` har total, per_image, with_detection_share och mean_confidence vid 0,25/0,4/0,5/0,7 för varje körning.
- AC5: rapporten har tabellerna "Skillnaden mot den publicerade modellens 704" (Δ mAP50-95, sammanvägd spridning, bedömning, Δ detektioner, Δ körtid, Δ VRAM), per vy och detektioner per tröskel.
- AC6: tabellen "Detektionsprestanda per träningsupplösning" har Körtid och Högsta VRAM per upplösning, och grafen `upplosning-kortid.png` visar körtiden.
- AC7: avsnittet "Upplösningen vid detektion i appen" hänvisar till `rfdetr_detector.py:53-69` och `yolo_detector.py:13-20`, och `checkpoint_resolution` i `results.json` visar 640/704/800/1280 för körningarna.
- AC8: rapportens körtabell har train/val i par och bilder, epoker, om vakten stoppade och körtid för alla tolv körningarna.
- AC9: `docs/rapporter/upplosning-rfdetr.md` med sex grafer i `docs/rapporter/bilder/` och en avslutande rekommendation.
- AC10: användarens dataset är oförändrat: 26 bilder, 26 labelfiler, `updated` 2026-11-20T19:32:04 och samma sha256 för `dataset.json` före och efter. Alla tränade modeller ligger i `~/.xray-detector/eval/task-179/`.
- AC11: rapporten har avsnittet Visuell kontroll med `upplosning-exempel.png` och en begränsning som säger vad antalet detektioner kan och inte kan visa.
- Sifferkontroll: varje tabellrad i rapporten är omräknad ur `results.json` och matchar.

Resultat: 704 når mAP50-95 0,342 ± 0,036, 1280 0,329 ± 0,073, 800 0,280 ± 0,042 och 640 0,241 ± 0,105. Bara 800 ligger utanför spridningen (-0,062). På `media/dvxray_test` vid 0,4 hittar 704 3,33 objekt per bild, 1280 2,61, 800 2,19 och 640 0,68. 1280 kostar +67 s per träning och +6218 MiB VRAM mot 704.

Tester: `uv run pytest -q -n auto` gav 1064 passed, 1 skipped. `uv run ruff check .` går igenom.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Utvärderingen är genomförd och rapporten ligger i `docs/rapporter/upplosning-rfdetr.md` med sex grafer i `docs/rapporter/bilder/`. Skriptet som tog fram underlaget är `scripts/resolution_eval.py` (prepare/run/report) och använder appens egna moduler för delning, export, träning och utvärdering. Användarens dataset rördes aldrig: indata kopierades till `~/.xray-detector/eval/task-179/`.

Vad som gjordes: appens dataset (13 bildpar, 77 objekt) delades 80/20 per bildpar. Tio bildpar tränades från RF-DETR large vid upplösning 1280, 800, 704 och 640, tre frön per upplösning, 100 epoker som tak, batch 4 och appens standardaugmentation. Batchen är den högsta som ryms vid 1280 på ett 16 GB-kort och är lika i alla tolv körningarna, så jämförelsen gäller upplösningen. Varje modell utvärderades mot de tre held-out-paren (23 objekt) och mot de 56 oannoterade bilderna i `media/dvxray_test` vid trösklarna 0,25/0,4/0,5/0,7.

Resultat: 704 ger högst mAP50-95 (0,342 ± 0,036), före 1280 (0,329 ± 0,073), 800 (0,280 ± 0,042) och 640 (0,241 ± 0,105). Bara 800 ligger utanför spridningen (-0,062); 1280 och 640 ligger inom den. På de oannoterade bilderna vid appens tröskel 0,4 hittar 704 3,33 objekt per bild, 1280 2,61, 800 2,19 och 640 0,68, och 640 har lägst medelkonfidens (0,28 mot 0,49). 1280 kostar +67 s per träning och +6218 MiB VRAM mot 704, med en topp på 15948 MiB av kortets 16303 MiB.

Upplösningen vid detektion: RF-DETR kör i modellens egen upplösning, alltså den den tränades med, eftersom `from_checkpoint` läser tillbaka `model_config` och `predict` använder den när ingen annan anges (`rfdetr_detector.py:53-69`). `checkpoint_resolution` i `results.json` bekräftar 640/704/800/1280 för körningarna. YOLO följer i stället källans upplösning, avrundad uppåt till en multipel av 32 (`yolo_detector.py:13-20`), så en 1280x720-ram körs i 1280x736. Träningsupplösningen är alltså den upplösning användaren får i detektionsvyn för RF-DETR, men inte för YOLO.

Slutsats: använd 704. Att träna i bildernas egen upplösning ger ingen mätbar vinst men kostar cirka 80 % längre träning, 6 GB mer VRAM och ungefär tre gånger så mycket räknearbete per bildruta. 640 tappar både mAP och antal säkra detektioner. Lägg arbetet på fler annoterade bildpar i stället.

Risker och uppföljning: utvärderingsuppsättningen är 6 bilder och 23 objekt, så enskilda objekt flyttar mAP. Spridningen för 640 drivs av en körning som föll ihop (mAP50-95 0,124 och inga detektioner vid 0,4). `media/dvxray_test` saknar facit, så antalet detektioner mäter mängd och konfidens, inte träffsäkerhet; den visuella kontrollen visar att alla upplösningar sätter rutorna på samma objekt.

Verifiering: `uv run pytest -q -n auto` gav 1064 passed, 1 skipped. `uv run ruff check .` går igenom. Användarens dataset är oförändrat (26 bilder, 26 labelfiler, samma `updated`-tidsstämpel och samma sha256 för `dataset.json`). Varje tabellrad i rapporten är omräknad ur `results.json` och matchar.
<!-- SECTION:FINAL_SUMMARY:END -->
