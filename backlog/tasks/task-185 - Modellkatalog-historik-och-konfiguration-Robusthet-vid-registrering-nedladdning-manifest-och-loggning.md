---
id: TASK-185
title: >-
  Modellkatalog, historik och konfiguration - Robusthet vid registrering,
  nedladdning, manifest och loggning
status: To Do
assignee: []
created_date: '2026-11-27T15:42:09Z'
labels: []
dependencies: []
references:
  - xray_detector/application/model_registry.py
  - xray_detector/application/training_history.py
  - xray_detector/application/app_config.py
priority: medium
type: bug
ordinal: 477000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
I `ModelCatalog` klassas en egen lokal modell eller URL vars namn börjar med `trained` felaktigt som en tränad körning, vilket blockerar namnbyte och kan radera fel katalog. `add_from_url` validerar inte `http`/`https`, buffrar hela viktfilen i RAM och lämnar partiella filer kvar vid fel. I `training_history` kraschar `_read_run` på korrupta manifest (t.ex. `TypeError` eller ogiltiga fält utanför `try`), och `duration_text` formaterar negativa varaktigheter som `-1 h 59 min`. I `app_config` hoppar `load_config_with_yaml` över `ensure_dirs()` när `config.yaml` finns, och `setup_logging` öppnar onödig filhandle samt lämnar kvar gamla handlers vid katalogbyte.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Katalognycklar i `ModelCatalog` kan aldrig kollidera med `trained-`-prefixet och blanka etiketter faller tillbaka på filstammen
- [ ] #2 `add_from_url` tillåter bara `http`/`https`, strömmar till temporärfil med atomisk ersättning och städar upp vid fel
- [ ] #3 `_read_run` hanterar korrupta eller icke-objekt-manifest utan att krascha `training_runs()`, och `duration_text` klipper negativa värden till 0
- [ ] #4 `load_config_with_yaml` säkerställer kataloger även när `config.yaml` används, och `setup_logging` byter ut gamla handlers utan att läcka filhandtag
- [ ] #5 Enhetstester verifierar samtliga fall
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
