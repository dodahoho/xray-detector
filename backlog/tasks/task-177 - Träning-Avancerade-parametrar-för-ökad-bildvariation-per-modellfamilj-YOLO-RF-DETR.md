---
id: TASK-177
title: >-
  Träning - Avancerade parametrar för ökad bildvariation per modellfamilj
  (YOLO/RF-DETR)
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-19T09:27:00Z'
updated_date: '2026-11-24T09:51:00Z'
labels: []
dependencies: []
priority: high
type: enhancement
ordinal: 299000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
RF-DETR och YOLO har en del avancerade träningsparametrar som inte är direkt kompatibla, tex när det kommer till automatisk augmentation av bilder i träningsdata.

RF-DETR har t ex scale_jitter och man kan även sicka in en konfiguration via aug_config. Därtill går det att nyttja tredjepartsramverk en albumentations och kornia genom modulen rfdetr[augment]

YOLO verkar kunna använda följande som parametrar till train() för att styra automatisk augmentation (öka bildvariationen syntetiskt):

    # Geometrisk augmentation
    mosaic=0.0,
    scale=0.0,
    translate=0.0,
    degrees=0.0,
    shear=0.0,
    perspective=0.0,

    # Spegling
    fliplr=0.5,
    flipud=0.5,

    # Bevara materialfärgerna
    hsv_h=0.0,
    hsv_s=0.0,
    hsv_v=0.0,

    # Ingen bildblandning
    mixup=0.0,
    cutmix=0.0,
    copy_paste=0.0,

Skapa en plan för hur dessa varianter kan stödjas i kod och anges via träningsvyn i GUI
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Augmentationen ligger i en familjemedveten Augmentation i domain med dagens YOLO-värden som default, så en körning utan egna val beter sig som förut
- [x] #2 YOLO får mosaic, close_mosaic, scale, translate, degrees, shear, perspective, fliplr, flipud, hsv_h/s/v, mixup, cutmix och copy_paste; RF-DETR får scale_jitter och aug_config för de parametrar familjen kan uttrycka
- [x] #3 Träningsvyns inställningar har en augmentationssektion som visar vald familjs parametrar och stänger av dem som inte gäller
- [x] #4 Värdena sparas i settings och följer med till träningsprocessen via kommandoraden
- [x] #5 Manifestets hyperparameters visar de augmentationsvärden körningen faktiskt använde
- [x] #6 RF-DETR med anpassad augmentation avvisas med ett tydligt fel i statusraden när albumentations saknas
- [x] #7 Tester täcker mappningen per familj, överföringen till träningsprocessen, manifestet och vyns familjeväxling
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
1. domain/training.py: Augmentation-dataclass med familjeneutrala fält (fliplr, flipud, degrees, scale, translate, shear, perspective, hsv_h/s/v), YOLO-only (mosaic, close_mosaic, mixup, cutmix, copy_paste) och RF-DETR-only (scale_jitter, custom). Default = dagens YOLO_HYPERPARAMETERS, så beteendet är oförändrat. Mappning yolo_augmentation() -> ultralytics-kwargs och rfdetr_augmentation() -> scale_jitter + aug_config (albumentations). JSON-av/på för kommandoraden.
2. TrainConfig.augmentation och TrainingWorker.command() skickar --augmentation <json>.
3. train_task.py: --augmentation parsas till Augmentation, _train_yolo skickar yolo_augmentation(), _train_rfdetr skickar scale_jitter/aug_config, _hyperparameters rapporterar värdena i manifestet.
4. ui/settings_dialog.py: AugmentationSection (FormCard) med fält per familj, sparar direkt i settings; augmentation(settings) läser tillbaka med fallback till default. training_view tar med sektionen i _settings_sections() med vald familj och läser augmentationen i _on_start; RF-DETR med custom utan albumentations avvisas.
5. pyproject.toml: rfdetr[train,augment] så augmentationsvägen går att installera med samma extra.
6. tests/test_training_augmentation.py: mappning per familj, CLI, manifest, familjeväxling i vyn, avvisandet utan albumentations.
7. docs/beteende.md och docs/arkitektur.md: augmentationsparametrarna och skillnaden mellan familjerna.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Implementerat:
- domain/training.py: Augmentation med familjeneutrala fält (fliplr, flipud, degrees, scale, translate, shear, perspective, hsv_h/s/v), YOLO-only (mosaic, close_mosaic, mixup, cutmix, copy_paste) och RF-DETR-only (scale_jitter, custom). Default är TASK-92:s YOLO-värden, så en körning utan egna val beter sig som förut. yolo_augmentation() och rfdetr_augmentation() mappar samma uppsättning till ramverkens egna namn; RF-DETR:s aug_config byggs bara när custom är valt, eftersom albumentations är ett valfritt extra. Albumentations gränser räknas om från YOLO:s andelar (nyans x 180, mättnad och ljushet x 255). to_json/from_json med tolerant tolkning: ett otydbart värde ger default i stället för ett undantag.
- TrainConfig.augmentation; TrainingWorker.command() skickar --augmentation <json>.
- train_task.py: --augmentation parsas till Augmentation innan TrainArgs byggs. _train_yolo skickar yolo_augmentation(), _train_rfdetr skickar scale_jitter/aug_config, _hyperparameters rapporterar samma värden i manifestet. YOLO_HYPERPARAMETERS delades i YOLO_TRAINING_PARAMETERS (optimizer, cos_lr, seed, deterministic) plus augmentationen, så manifestet och model.train-anropet byggs ur samma källa.
- ui/settings_dialog.py: AugmentationSection i träningsvyns inställningar med fält per familj; fält som vald familj inte kan använda stängs av (etikett och fält) i stället för att döljas. augmentation(settings) läser training/augmentation med fallback till default. Träningsvyn tar med sektionen med vald familj och läser augmentationen i _on_start.
- RF-DETR med egen pipeline avvisas med tydligt fel i statusraden när albumentations saknas, och train_task avvisar samma sak med kod 2 från CLI:t.
- pyproject.toml: rfdetr[train,augment], så augmentationsvägen installeras med samma extra.
- docs/beteende.md och docs/arkitektur.md beskriver parametrarna, skillnaden mellan familjerna och var mappningen bor.

Verifiering: tests/test_training_augmentation.py (17 tester) täcker mappningen per familj, CLI-överföringen, manifestet, vyns familjeväxling, sparandet i settings och avvisandet utan albumentations. Hela sviten: 1062 passed, 1 skipped. ruff check utan anmärkning.

Avgränsning: rfdetr:s augmentation_backend (kornia) exponeras inte. Det ändrar inte vilka transforms som finns, saknar HueSaturationValue och skulle låta vyn visa fält som tyst ignoreras; pipelinen byggs för paketets standardbackend (albumentations).

Rättelse efter granskning: rfdetr:s egen torchvision-väg har en horisontell spegling (RandomHorizontalFlip p=0.5) som går att slå av utan albumentations, genom att skicka aug_config={} i stället för None. Den exponerades inte, så vyn visade bara scale_jitter för RF-DETR. Vertikal spegling finns däremot inte alls i rfdetr:s egen väg: den kräver albumentations eller kornia, och det ska framgå av vyn i stället för att fältet bara är avstängt.

Rättat: Augmentation.native_flip styr rfdetr:s egen horisontella spegling. rfdetr_augmentation() skickar aug_config={} när den är avstängd och anpassad pipeline inte är vald, vilket hoppar över RandomHorizontalFlip utan albumentations. Vyn har kryssrutan Horisontell spegling (p=0.5), avstängd när egen pipeline är vald eftersom fälten då tar över, och hinten säger att vertikal spegling, rotation och exakta sannolikheter kräver egen pipeline.

Verifierat mot rfdetr 1.11.2: make_coco_transforms('train', 640, aug_config=None) ger [RandomSelect, RandomHorizontalFlip, ToImage, ToDtype, Normalize], aug_config={} ger [RandomSelect, ToImage, ToDtype, Normalize], och ingen albumentations behövs. Testerna utökade till 19 i tests/test_training_augmentation.py; hela sviten 1064 passed, 1 skipped.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Augmentationen är en egen, familjemedveten uppsättning i stället för en fast YOLO-konstant. Augmentation i domain/training.py bär de familjeneutrala fälten (spegling, rotation, omskalning, förskjutning, skevning, perspektiv och färg) plus det bara YOLO kan (mosaic, close_mosaic, mixup, cutmix, copy_paste) och det bara RF-DETR kan (scale_jitter, native_flip och en egen albumentations-pipeline). Defaultvärdena är TASK-92:s YOLO-värden, så en körning utan egna val beter sig som förut.

yolo_augmentation() och rfdetr_augmentation() mappar samma uppsättning till ramverkens egna namn, och både model.train-anropet och manifestets hyperparameters byggs ur dem, så det som står i manifestet är det körningen faktiskt använde. RF-DETR:s egen torchvision-väg har bara omskalning och horisontell spegling med fast sannolikhet 0.5: speglingen styrs med kryssrutan Horisontell spegling och stängs av med en tom aug_config, alltså utan albumentations. Vertikal spegling, rotation och exakta sannolikheter kräver den egna pipelinen, som bygger aug_config och därför kräver albumentations-extra:t; det står i vyns hint i stället för att fälten bara är avstängda. Albumentations gränser räknas om från YOLO:s andelar (nyans x 180, mättnad och ljushet x 255).

Träningsvyns inställningar har en augmentationssektion som visar vald familjs parametrar och stänger av resten i stället för att dölja dem, så värdena finns kvar när familjen byts tillbaka. Uppsättningen sparas som JSON i training/augmentation och följer med träningsprocessen på kommandoraden. En RF-DETR-körning med egen pipeline avvisas med ett tydligt fel i statusraden när albumentations saknas, och train_task avvisar samma sak med kod 2 från CLI:t. rfdetr-extra:t installerar nu rfdetr[train,augment].

Verifiering: 19 tester i tests/test_training_augmentation.py täcker mappningen per familj, överföringen till träningsprocessen, manifestet, vyns familjeväxling, sparandet i settings och avvisandet utan albumentations. Mappningen är dessutom körd mot rfdetr 1.11.2: aug_config=None ger RandomHorizontalFlip i träningspipelinen, aug_config={} ger ingen, utan albumentations installerat. Hela sviten: 1064 passed, 1 skipped. ruff check utan anmärkning. docs/beteende.md och docs/arkitektur.md är uppdaterade.

Risk och uppföljning: augmentationsvärdena är inte omtränade mot datasetet, så de är en utgångspunkt och inte en optimerad konfiguration. rfdetr:s augmentation_backend (kornia) exponeras medvetet inte: det ändrar inte vilka transforms som finns, saknar HueSaturationValue och skulle låta vyn visa fält som tyst ignoreras.
<!-- SECTION:FINAL_SUMMARY:END -->
