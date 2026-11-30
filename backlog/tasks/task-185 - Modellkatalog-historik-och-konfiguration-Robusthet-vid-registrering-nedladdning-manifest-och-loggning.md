---
id: TASK-185
title: >-
  Modellkatalog, historik och konfiguration - Robusthet vid registrering,
  nedladdning, manifest och loggning
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-27T15:42:09Z'
updated_date: '2026-11-27T18:52:00Z'
labels: []
dependencies: []
references:
  - xray_detector/application/model_registry.py
  - xray_detector/application/training_history.py
  - xray_detector/application/app_config.py
priority: medium
type: bug
ordinal: 649000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
I `ModelCatalog` klassas en egen lokal modell eller URL vars namn börjar med `trained` felaktigt som en tränad körning, vilket blockerar namnbyte och kan radera fel katalog. `add_from_url` validerar inte `http`/`https`, buffrar hela viktfilen i RAM och lämnar partiella filer kvar vid fel. I `training_history` kraschar `_read_run` på korrupta manifest (t.ex. `TypeError` eller ogiltiga fält utanför `try`), och `duration_text` formaterar negativa varaktigheter som `-1 h 59 min`. I `app_config` hoppar `load_config_with_yaml` över `ensure_dirs()` när `config.yaml` finns, och `setup_logging` öppnar onödig filhandle samt lämnar kvar gamla handlers vid katalogbyte.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Katalognycklar i `ModelCatalog` kan aldrig kollidera med `trained-`-prefixet och blanka etiketter faller tillbaka på filstammen
- [x] #2 `add_from_url` tillåter bara `http`/`https`, strömmar till temporärfil med atomisk ersättning och städar upp vid fel
- [x] #3 `_read_run` hanterar korrupta eller icke-objekt-manifest utan att krascha `training_runs()`, och `duration_text` klipper negativa värden till 0
- [x] #4 `load_config_with_yaml` säkerställer kataloger även när `config.yaml` används, och `setup_logging` byter ut gamla handlers utan att läcka filhandtag
- [x] #5 Enhetstester verifierar samtliga fall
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
1. model_registry._unique_key: en egen modell får aldrig en nyckel med trained--prefixet; blanka etiketter faller tillbaka på filstammen i add_local/add_from_url.
2. add_from_url: bara http/https, strömma till en temporärfil med atomisk ersättning och städa upp vid fel.
3. training_history._read_run: validera att manifestet är ett objekt och läs fälten med tåliga hjälpare så ett trasigt manifest ger None i stället för krasch; duration_text klipper negativa värden till 0.
4. app_config.load_config_with_yaml: ensure_dirs() även när config.yaml används; setup_logging byter ut gamla app.log-handlers utan att öppna en extra filhandle.
5. Enhetstester för samtliga fall.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
_unique_key prefixar en etikett som börjar med trained med model-, så en egen modell aldrig klassas som en tränad körning. _label faller tillbaka på filstammen. add_from_url kräver http/https och strömmar till en temporärfil som byts ut atomärt och städas vid fel. _read_run validerar att manifestet är ett objekt och läser fälten med tåliga hjälpare. duration_text klipper negativa värden. load_config_with_yaml anropar ensure_dirs även med config.yaml, och setup_logging byter ut gamla app.log-handlers utan extra filhandle.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Modellkatalogen, historiken och konfigurationen tål trasig indata och städar efter sig. Verifierat med tests/test_model_catalog.py, test_training_history.py, test_app_config.py och test_model_settings.py samt hela sviten.
<!-- SECTION:FINAL_SUMMARY:END -->
