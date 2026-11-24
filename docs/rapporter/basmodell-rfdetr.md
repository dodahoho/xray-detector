# Basmodellens betydelse vid ett litet dataset

**Uppgift:** TASK-178 · **Basmodeller:** RF-DETR large (COCO) och RF-DETR large dvxray · **Epoker:** 100 · **Bildstorlek:** 800 · **Batch:** 8

Rapporten mäter om det lönar sig att utgå från en basmodell som redan är tränad på röntgenbilder när datasetet är litet. Samma dataset tränas från RF-DETR large, som bara sett vanliga foton, och från RF-DETR large dvxray, som är tränad på röntgenbilder. Båda utvärderas mot samma fasta delmängd av appens dataset och mot samma oannoterade röntgenbilder utanför träningen.

## Sammanfattning

* RF-DETR large dvxray når mAP50-95 0.270 mot 0.353 för RF-DETR large, alltså -0.083. Spridningen mellan upprepningarna är 0.037 respektive 0.033, så skillnaden är större än spridningen.
* På de oannoterade bilderna hittar dvxray-modellerna 2.25 objekt per bild mot 1.99 för COCO-modellerna vid appens tröskel 0,4, alltså +0.26 per bild, en skillnad inom spridningen. Vid 0,7 är skillnaden +0.63 per bild till dvxray-modellens fördel.
* Störst skillnad mellan basmodellerna är det i vy 1 (dvxray − COCO -0.110).

## Metod

### Dataset och fast utvärderingsuppsättning

Appens dataset innehåller 13 bildpar (77 objekt) och delas med appens egen `train_val_split` (80 % till train, seed 42):

| Del | Bildpar | Objekt | Används till |
|---|---|---|---|
| train_base | 10 | 54 | Träning |
| eval_fixed | 3 | 23 | Utvärdering, aldrig tränad på |

Träningsdelen exporteras med appens `export_rfdetr`, som delar den i train, valid och test per bildpar. Utvärderingsdelen kopieras en gång i `prepare` och rörs sedan aldrig.

### Basmodellerna

| Basmodell | Vikter | Tränad på | Klasser i huvudet |
|---|---|---|---|
| RF-DETR large | `rfdetr-large` (paketets vikter) | COCO, vanliga foton | 90 |
| RF-DETR large dvxray | `models/checkpoint_best_total.pth` | DvXray, röntgenbilder | 15 |

Träningen byter ut klasshuvudet mot datasetets enda klass, så det som jämförs är representationsinlärningen och inte klasslistan.

### Träningen

Träningen körs med appens `train_task` i en egen process, precis som träningsvyn startar den: 100 epoker som tak, bildstorlek 800, batch 8 och appens standardaugmentation. Överträningsvakten är på, alltså appens standardinställning, så rfdetr-paketets egen early stopping (patience 10) kan avsluta en körning i förtid. Varje basmodell körs med tre frön (42, 43, 44), eftersom RF-DETR-träningen inte är deterministisk ens med samma frö.

### Mätningen

Varje tränad modell utvärderas med appens `evaluate_run` mot `eval_fixed` med split `all`. mAP räknas över hela precision/recall-kurvan vid konfidenströskel 0,01, och driftläget är den tröskel som ger 95 % recall. Per vy delas bilderna efter sin plats i bildparet, samma uppdelning som utvärderingsvyn visar.

Appens `falsklarm per bild` räknas bara på bilder utan objekt. Den fasta utvärderingsuppsättningen har inga sådana, så måttet är alltid noll och redovisas som det är. Som komplement räknas **falska detektioner per bild**: de detektioner vid driftströskeln som inte matchar något facit.

Driftströskeln hamnade på 0,01 för alla körningar, alltså detektorns lägsta tröskel: ingen körning når 95 % recall vid en högre tröskel. Recall-siffran är därför recall vid den tröskeln, och falska detektioner per bild är räknade vid samma tröskel.

Antalet detektioner räknas med appens `evaluate_detections` på de 56 oannoterade bilderna i `media/dvxray_test` vid trösklarna 0,25, 0,4, 0,5 och 0,7. Tröskeln 0,4 är appens egen för källor utan facit, alltså det antal detektioner användaren ser i detektionsvyn.

## Resultat med överträningsvakten på

### Körningarna

| Körning | Basmodell | Frö | Train (par/bilder) | Val (par/bilder) | Epoker | Stoppad av vakten | Körtid |
|---|---|---|---|---|---|---|---|
| coco-s42 | RF-DETR large | 42 | 8/16 | 1/2 | 24/100 | ja | 97 s |
| coco-s43 | RF-DETR large | 43 | 8/16 | 1/2 | 34/100 | ja | 141 s |
| coco-s44 | RF-DETR large | 44 | 8/16 | 1/2 | 30/100 | ja | 122 s |
| dvxray-s42 | RF-DETR large dvxray | 42 | 8/16 | 1/2 | 28/100 | ja | 109 s |
| dvxray-s43 | RF-DETR large dvxray | 43 | 8/16 | 1/2 | 38/100 | ja | 140 s |
| dvxray-s44 | RF-DETR large dvxray | 44 | 8/16 | 1/2 | 38/100 | ja | 139 s |

Train- och val-bilderna är de appens export gav. Val-bilderna används bara för early stopping och val av bästa checkpoint; mätningen sker mot `eval_fixed`.

### Detektionsprestanda på den fasta utvärderingsuppsättningen

![Detektionsprestanda per basmodell](bilder/basmodell-map.png)

| Basmodell | mAP50-95 | mAP50 | Recall vid driftströskeln | Falska detektioner/bild | Epoker |
|---|---|---|---|---|---|
| RF-DETR large | 0.353 ± 0.037 | 0.821 ± 0.083 | 0.97 | 55.94 | 29 |
| RF-DETR large dvxray | 0.270 ± 0.033 | 0.681 ± 0.107 | 0.91 | 56.11 | 35 |

Skillnaden i mAP50-95 är -0.083 för dvxray-modellen mot COCO-modellen. Med upprepningarnas spridning blir den sammanvägda standardavvikelsen 0.050, så skillnaden är större än spridningen.

Per vy, mAP50-95 (medel över upprepningarna):

| Basmodell | vy 1 | vy 2 |
|---|---|---|
| RF-DETR large | 0.401 ± 0.012 | 0.335 ± 0.055 |
| RF-DETR large dvxray | 0.292 ± 0.046 | 0.272 ± 0.019 |

Störst skillnad, räknat till beloppet, är det i vy 1 (-0.110). Båda vyerna drar åt samma håll, så skillnaden är inte en enkelvyseffekt.

### Antal detektioner på de oannoterade bilderna

![Detektioner per bild](bilder/basmodell-detektioner.png)

| Basmodell | 0,25 | 0,4 | 0,5 | 0,7 | Totalt vid 0,4 | Bilder med träff | Medelkonfidens |
|---|---|---|---|---|---|---|---|
| RF-DETR large | 3.44 ± 1.87 | 1.99 ± 0.30 | 1.32 ± 0.36 | 0.51 ± 0.45 | 111 | 82% | 0.59 |
| RF-DETR large dvxray | 2.88 ± 0.58 | 2.25 ± 0.44 | 2.03 ± 0.21 | 1.14 ± 0.35 | 126 | 90% | 0.69 |

![Detektioner per tröskel](bilder/basmodell-trosklar.png)

Vid appens tröskel 0,4 skiljer det +0.26 detektioner per bild, med en sammanvägd standardavvikelse på 0.53. Skillnaden är mindre än spridningen och ska läsas som brus.

Vid den högsta tröskeln, 0,7, skiljer det +0.63 per bild (1.14 mot 0.51), med en sammanvägd standardavvikelse på 0.57. Skillnaden är större än spridningen. Att skillnaden växer med tröskeln betyder att dvxray-modellerna behåller fler säkra träffar på röntgenbilder, inte bara fler larm.

### Visuell kontroll

![Exempel på detektioner](bilder/basmodell-exempel.png)

Bilden visar den bästa körningen per basmodell på två av de oannoterade bilderna, vid tröskeln 0,4. Kontrollen är till för att se om detektionerna sitter på objekt som liknar datasetets klass och inte bara är larm. I den här körningen sitter rutorna på blixtlåsens löpare i båda modellerna, och dvxray-modellen hittar fler av dem, alltså inte bara fler larm.

## Kontroll med överträningsvakten av

Vakten kan stoppa de två basmodellerna vid olika epoker, och då mäter jämförelsen delvis när vakten slog till i stället för basmodellernas kvalitet. Kontrollen kör därför samma två basmodeller med vakten av och ett frö (42), med samma epoktak.

| Basmodell | mAP50-95 med vakt | Epoker med vakt | mAP50-95 utan vakt | Epoker utan vakt | Detektioner/bild utan vakt |
|---|---|---|---|---|---|
| RF-DETR large | 0.353 | 29 | 0.295 | 100/100 | 2.79 |
| RF-DETR large dvxray | 0.270 | 35 | 0.259 | 100/100 | 2.41 |

## Resonemang

* Skillnaden i mAP50-95 är -0.083 och den sammanvägda standardavvikelsen 0.050. Skillnaden är större än spridningen.
* På de oannoterade bilderna skiljer det +0.26 detektioner per bild vid tröskeln 0,4, alltså inom spridningen. Vid 0,7 skiljer det +0.63 (1.14 mot 0.51), så dvxray-modellerna behåller fler säkra träffar på röntgenbilder. Utan facit går det inte att säga om träffarna är rätt; den visuella kontrollen är ett stickprov.
* Båda basmodellerna tränas med samma 3 upprepningar och samma bilder, så skillnaden kan inte förklaras av datasetet eller inställningarna.
* Vakten lät dvxray-körningarna gå längre (35 epoker) än COCO-körningarna (29 epoker).

## Begränsningar

* Utvärderingsuppsättningen är 3 bildpar, 6 bilder och 23 objekt. Ett enda objekt flyttar mAP märkbart, så skillnader i storlek med bruset ska läsas som osäkra även när de är större än spridningen.
* RF-DETR-exporten delar träningsdelen i train, valid och test, så val-delen blir ett bildpar. Early stopping vilar alltså på två bilder, vilket gör antalet epoker känsligt.
* `media/dvxray_test` saknar annoteringar. Antalet detektioner mäter hur mycket modellen hittar, inte hur många som är rätt: en modell som larmar på allt får höga tal. Den visuella kontrollen är ett stickprov och inget facit.
* Bilderna i `media/dvxray_test` antas inte ingå i någon av basmodellernas träning. Det går inte att verifiera i repot; om dvxray-vikterna tränats på just de bilderna får dvxray-modellen en fördel som inte är representativ.
* Basmodellerna har olika många klasser i huvudet (90 mot 15). Träningen byter ut huvudet, men basmodellernas särdrag kan ändå påverka hur snabbt det nya huvudet lär sig.
* Rapporten mäter bara RF-DETR large i två versioner. Andra storlekar och familjer kan svara annorlunda på samma dataset.

## Rekommendation

RF-DETR large är bättre: 0.083 högre mAP50-95 (0.353 mot 0.270). På det här datasetet lönar det sig alltså inte att utgå från röntgenbasmodellen, trots att den är tränad på samma bildtyp. Den behåller visserligen fler säkra detektioner på de oannoterade röntgenbilderna, men det väger inte upp den lägre träffsäkerheten på appens egen klass. Lägg arbetet på fler annoterade bildpar i stället.

## Underlag

Resultatfilerna ligger i `~/.xray-detector/eval/task-178` utanför repot: `results.json` med alla körningar, `control.json` med kontrollen och `runs/` och `control/` med dataset, export, träningsmanifest och modell för varje körning. Skriptet som tog fram dem är `scripts/base_model_eval.py`.
