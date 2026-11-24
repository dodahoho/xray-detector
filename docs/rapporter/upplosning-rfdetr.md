# Träningsupplösningens betydelse för RF-DETR large

**Uppgift:** TASK-179 · **Basmodell:** RF-DETR large · **Upplösningar:** 1280, 800, 704, 640 · **Epoker:** 100 · **Batch:** 4

Rapporten mäter hur mycket detektionsprestandan skiljer sig när samma dataset tränas med olika upplösning. Appens bilder är 1280x720 pixlar, RF-DETR large är publicerad med upplösning 704, och träningsvyn föreslår bildernas egen upplösning när användaren inte väljer något. Fyra upplösningar tränas därför från samma basmodell med samma inställningar, och varje modell mäts mot samma fasta utvärderingsdel av datasetet och mot samma oannoterade röntgenbilder.

## Sammanfattning

* Högst mAP50-95 når upplösning 704: 0.342 ± 0.036.
* 1280 px ger -0.014 mAP50-95 mot 704, alltså mindre än spridningen och ska läsas som brus. Spridningen för den upplösningen är större än skillnaden, så en enstaka körning avgör.
* 800 px ger -0.062 mAP50-95 mot 704, alltså större än spridningen.
* 640 px ger -0.102 mAP50-95 mot 704, alltså mindre än spridningen och ska läsas som brus. Spridningen för den upplösningen är större än skillnaden, så en enstaka körning avgör.
* Vid appens tröskel 0,4 hittar 704 3.33 objekt per bild på de oannoterade bilderna, 1280 px 2.61, 800 px 2.19, 640 px 0.68.
* 1280 kostar +67 s per träning och +6218 MiB VRAM mot 704, utan att ge bättre mAP.

## Metod

### Dataset och fast utvärderingsuppsättning

Appens dataset innehåller 13 bildpar (77 objekt) och delas med appens egen `train_val_split` (80 % till train, seed 42):

| Del | Bildpar | Objekt | Används till |
|---|---|---|---|
| train_base | 10 | 54 | Träning |
| eval_fixed | 3 | 23 | Utvärdering, aldrig tränad på |

Träningsdelen exporteras med appens `export_rfdetr`, som delar den i train, valid och test per bildpar. Utvärderingsdelen kopieras en gång i `prepare` och rörs sedan aldrig.

### Upplösningarna

| Upplösning | Varför den är med |
|---|---|
| 1280 | Bildernas egen upplösning, alltså det träningsvyn föreslår |
| 800 | Mellanläge, samma som TASK-178 använde |
| 704 | RF-DETR large:s publicerade upplösning |
| 640 | Appens standard för bildstorlek |

RF-DETR delar bilden i patchar om 16 pixlar över två fönster, så upplösningen måste vara delbar med 32. Alla fyra värdena går därför att använda som de är. Upplösningen ändrar modellens positionskodningar, så varje värde ger en egen arkitektur och inte samma modell med olika indata.

### Träningen

Träningen körs med appens `train_task` i en egen process, precis som träningsvyn startar den: 100 epoker som tak, batch 4 och appens standardaugmentation. Batchen är lika i alla körningar, eftersom jämförelsen ska gälla upplösningen; värdet är det högsta som ryms vid 1280 på ett 16 GB-kort. Överträningsvakten är på, alltså appens standardinställning, så rfdetr-paketets egen early stopping (patience 10) kan avsluta en körning i förtid. Varje upplösning körs med tre frön (42, 43, 44), eftersom RF-DETR-träningen inte är deterministisk ens med samma frö.

Högsta VRAM pollas med `nvidia-smi` varannan halvsekund under körningen. Värdet är hela kortets användning, alltså inklusive det som redan låg där före körningen.

### Mätningen

Varje tränad modell utvärderas med appens `evaluate_run` mot `eval_fixed` med split `all`. mAP räknas över hela precision/recall-kurvan vid konfidenströskel 0,01, och driftläget är den tröskel som ger 95 % recall. Per vy delas bilderna efter sin plats i bildparet, samma uppdelning som utvärderingsvyn visar.

Appens `falsklarm per bild` räknas bara på bilder utan objekt. Den fasta utvärderingsuppsättningen har inga sådana, så måttet är alltid noll och redovisas som det är. Som komplement räknas **falska detektioner per bild**: de detektioner vid driftströskeln som inte matchar något facit.

Driftströskeln hamnade på 0,01 för alla körningar, alltså detektorns lägsta tröskel: ingen körning når 95 % recall vid en högre tröskel. Recall-siffran är därför recall vid den tröskeln, och falska detektioner per bild är räknade vid samma tröskel. Det är därför de talen är höga och inte går att jämföra med detektionsvyns tröskel 0,4.

Antalet detektioner räknas med appens `evaluate_detections` på de 56 oannoterade bilderna i `media/dvxray_test` vid trösklarna 0,25, 0,4, 0,5 och 0,7. Tröskeln 0,4 är appens egen för källor utan facit, alltså det antal detektioner användaren ser i detektionsvyn.

### Upplösningen vid detektion i appen

De två modellfamiljerna väljer upplösning på olika sätt, och det påverkar hur resultatet ska läsas:

| Familj | Upplösning vid detektion | Kod |
|---|---|---|
| RF-DETR | Modellens egen, alltså den den skapades eller tränades med. En tränad vikt bär sin upplösning i `model_config`, och `predict` använder den när ingen annan anges. | `infrastructure/detectors/rfdetr_detector.py:53-69`, `RfDetrDetector._detect` |
| YOLO | Källans egen, avrundad uppåt till en multipel av 32 inom 320-1920. En 1280x720-ram körs alltså i 1280x736. | `infrastructure/detectors/yolo_detector.py:13-20`, `input_size_for` |

RF-DETR följer alltså inte källans upplösning: en modell tränad i 640 kör också inferensen i 640, och en modell tränad i 1280 kör den i 1280. Det betyder att träningsupplösningen är den upplösning användaren faktiskt får i detektionsvyn, och att en hög träningsupplösning kostar tid vid varje bildruta. YOLO skalar i stället varje ram till källans storlek, så där bestämmer kameran och inte träningen vilken upplösning inferensen kör i.

Varje tränad vikt bär sin egen upplösning: `checkpoint_resolution` i `results.json` är 640, 704, 800, 1280 för körningarna, alltså samma värde som träningen fick. Det är den upplösning appens RF-DETR-detektor kör inferensen i, så en modell tränad i 1280 räknar ungefär tre gånger så mycket per bildruta som en modell tränad i 704, och fyra gånger så mycket som en i 640.

## Resultat

### Körningarna

| Körning | Upplösning | Frö | Train (par/bilder) | Val (par/bilder) | Epoker | Stoppad av vakten | Körtid | Högsta VRAM |
|---|---|---|---|---|---|---|---|---|
| r1280-s42 | 1280 | 42 | 8/16 | 1/2 | 29/100 | ja | 132 s | 15944 MiB |
| r1280-s43 | 1280 | 43 | 8/16 | 1/2 | 26/100 | ja | 163 s | 15949 MiB |
| r1280-s44 | 1280 | 44 | 8/16 | 1/2 | 25/100 | ja | 158 s | 15951 MiB |
| r800-s42 | 800 | 42 | 8/16 | 1/2 | 24/100 | ja | 84 s | 10725 MiB |
| r800-s43 | 800 | 43 | 8/16 | 1/2 | 27/100 | ja | 92 s | 10725 MiB |
| r800-s44 | 800 | 44 | 8/16 | 1/2 | 25/100 | ja | 88 s | 10727 MiB |
| r704-s42 | 704 | 42 | 8/16 | 1/2 | 27/100 | ja | 88 s | 9723 MiB |
| r704-s43 | 704 | 43 | 8/16 | 1/2 | 27/100 | ja | 85 s | 9733 MiB |
| r704-s44 | 704 | 44 | 8/16 | 1/2 | 24/100 | ja | 78 s | 9735 MiB |
| r640-s42 | 640 | 42 | 8/16 | 1/2 | 24/100 | ja | 76 s | 9353 MiB |
| r640-s43 | 640 | 43 | 8/16 | 1/2 | 25/100 | ja | 78 s | 9353 MiB |
| r640-s44 | 640 | 44 | 8/16 | 1/2 | 24/100 | ja | 75 s | 9369 MiB |

Train- och val-bilderna är de appens export gav. Val-bilderna används bara för early stopping och val av bästa checkpoint; mätningen sker mot `eval_fixed`.

### Detektionsprestanda på den fasta utvärderingsuppsättningen

![Detektionsprestanda per upplösning](bilder/upplosning-map.png)

| Upplösning | mAP50-95 | mAP50 | Recall vid driftströskeln | Falska detektioner/bild | Epoker | Körtid | Högsta VRAM |
|---|---|---|---|---|---|---|---|
| 1280 | 0.329 ± 0.073 | 0.771 ± 0.100 | 0.97 | 76.22 | 27 | 151 s | 15948 MiB |
| 800 | 0.280 ± 0.042 | 0.706 ± 0.069 | 0.96 | 75.17 | 25 | 88 s | 10726 MiB |
| 704 | 0.342 ± 0.036 | 0.795 ± 0.047 | 0.93 | 112.89 | 26 | 84 s | 9730 MiB |
| 640 | 0.241 ± 0.105 | 0.584 ± 0.210 | 0.97 | 117.17 | 24 | 76 s | 9358 MiB |

![mAP50-95 per upplösning](bilder/upplosning-kurva.png)

Skillnaden mot den publicerade modellens 704, som är det värde en användare annars får utan att välja:

| Upplösning | Δ mAP50-95 mot 704 | Sammanvägd spridning | Bedömning | Δ detektioner/bild vid 0,4 | Δ körtid | Δ VRAM |
|---|---|---|---|---|---|---|
| 1280 | -0.014 | 0.081 | mindre än spridningen och ska läsas som brus | -0.71 | +67 s | +6218 MiB |
| 800 | -0.062 | 0.055 | större än spridningen | -1.14 | +4 s | +995 MiB |
| 640 | -0.102 | 0.111 | mindre än spridningen och ska läsas som brus | -2.64 | -7 s | -372 MiB |

Per vy, mAP50-95 (medel över upprepningarna):

| Upplösning | vy 1 | vy 2 |
|---|---|---|
| 1280 | 0.345 ± 0.100 | 0.336 ± 0.044 |
| 800 | 0.319 ± 0.066 | 0.270 ± 0.033 |
| 704 | 0.375 ± 0.042 | 0.328 ± 0.038 |
| 640 | 0.266 ± 0.058 | 0.240 ± 0.127 |

### Antal detektioner på de oannoterade bilderna

![Detektioner per bild](bilder/upplosning-detektioner.png)

| Upplösning | 0,25 | 0,4 | 0,5 | 0,7 | Totalt vid 0,4 | Bilder med träff | Medelkonfidens |
|---|---|---|---|---|---|---|---|
| 1280 | 5.12 ± 1.16 | 2.61 ± 0.19 | 1.53 ± 0.34 | 0.02 ± 0.04 | 146 | 85% | 0.52 |
| 800 | 8.73 ± 5.16 | 2.19 ± 1.04 | 0.33 ± 0.48 | 0.00 ± 0.00 | 123 | 77% | 0.46 |
| 704 | 8.26 ± 4.63 | 3.33 ± 1.30 | 1.17 ± 0.38 | 0.00 ± 0.00 | 186 | 92% | 0.49 |
| 640 | 5.48 ± 3.17 | 0.68 ± 0.75 | 0.00 ± 0.00 | 0.00 ± 0.00 | 38 | 36% | 0.28 |

![Detektioner per tröskel](bilder/upplosning-trosklar.png)

Vid appens tröskel 0,4 skiljer det -0.71 detektioner per bild mellan 1280 och 704, med en sammanvägd standardavvikelse på 1.31. Skillnaden är mindre än spridningen och ska läsas som brus.

Vid appens tröskel 0,4 skiljer det -1.14 detektioner per bild mellan 800 och 704, med en sammanvägd standardavvikelse på 1.66. Skillnaden är mindre än spridningen och ska läsas som brus.

Vid appens tröskel 0,4 skiljer det -2.64 detektioner per bild mellan 640 och 704, med en sammanvägd standardavvikelse på 1.50. Skillnaden är större än spridningen.

### Körtid och minne

![Körtid per upplösning](bilder/upplosning-kortid.png)

Körtiden är hela träningen inklusive modellbygge och export, medan VRAM är det högsta `nvidia-smi` såg under samma tid.

### Visuell kontroll

![Exempel på detektioner](bilder/upplosning-exempel.png)

Bilden visar den bästa körningen per upplösning på två av de oannoterade bilderna, vid tröskeln 0,4. Kontrollen är till för att se om detektionerna sitter på samma objekt i alla upplösningar och inte bara är fler larm. Alla fyra upplösningarna sätter rutorna på samma objekt, blixtlåsens löpare, så skillnaden mellan dem ligger i hur säkra de är och inte i vad de hittar. 640 ritar klart färst rutor, vilket stämmer med att modellen behåller färre säkra träffar vid den upplösningen.

## Resonemang

* Bäst mAP50-95 når 704 px med 0.342 ± 0.036. Spridningen mellan de tre upprepningarna är alltså i samma storleksordning som de skillnader som syns mellan upplösningarna, vilket sätter en gräns för hur säkra slutsatserna kan bli på det här datasetet.
* 1280 px ligger -0.014 från 704 i mAP50-95, med en sammanvägd standardavvikelse på 0.081. Skillnaden är mindre än spridningen och ska läsas som brus.
* 800 px ligger -0.062 från 704 i mAP50-95, med en sammanvägd standardavvikelse på 0.055. Skillnaden är större än spridningen.
* 640 px ligger -0.102 från 704 i mAP50-95, med en sammanvägd standardavvikelse på 0.111. Skillnaden är mindre än spridningen och ska läsas som brus.
* Att träna i bildernas egen upplösning, 1280, kostar +67 s per körning och +6218 MiB VRAM mot 704. Toppen ligger på 15948 MiB av kortets 16303 MiB, alltså nära gränsen, och eftersom RF-DETR kör inferensen i modellens egen upplösning kostar 1280 också tid vid varje bildruta i detektionsvyn. Utan en mätbar vinst i mAP är det en kostnad utan motprestation.
* 640 är den enda upplösning som tappar tydligt i antal detektioner: 0.68 per bild vid 0,4 mot 3.33 för 704, och medelkonfidensen 0.28 mot 0.49. Modellen behåller alltså färre säkra träffar, vilket är vad man väntar sig när pixlarna för små objekt försvinner. En av 640-körningarna föll dessutom ihop helt (mAP50-95 0,124 och inga detektioner alls vid 0,4), så spridningen för 640 drivs av en enda körning.
* Antalet detektioner på de oannoterade bilderna mäter mängd och konfidens, inte träffsäkerhet. En upplösning som hittar fler objekt där kan antingen vara känsligare eller larma mer; den visuella kontrollen och mAP mot `eval_fixed` avgör vilket.

## Begränsningar

* Utvärderingsuppsättningen är 3 bildpar, 6 bilder och 23 objekt. Ett enda objekt flyttar mAP märkbart, så skillnader i storlek med bruset ska läsas som osäkra även när de är större än spridningen.
* RF-DETR-exporten delar träningsdelen i train, valid och test, så val-delen blir ett bildpar. Early stopping vilar alltså på två bilder, vilket gör antalet epoker känsligt.
* `media/dvxray_test` saknar annoteringar. Antalet detektioner mäter hur mycket modellen hittar, inte hur många som är rätt: en modell som larmar på allt får höga tal. Den visuella kontrollen är ett stickprov och inget facit.
* Bilderna i `media/dvxray_test` antas inte ingå i basmodellens träning. Det går inte att verifiera i repot.
* Batchen är satt efter vad som ryms vid 1280. En mindre batch ger fler optimeringssteg per epok, så en lägre upplösning hade kunnat få en annan fördel om batchen hade fått växa. Jämförelsen gäller alltså upplösningen vid en fast batch, inte den bästa möjliga inställningen per upplösning.
* Rapporten mäter bara RF-DETR large. Andra storlekar och familjer kan svara annorlunda på samma dataset.

## Rekommendation

Använd 704 px, den publicerade modellens egen upplösning. Den ger högst mAP50-95 (0.342 ± 0.036), är billigast att träna och kräver ingen omräkning av positionskodningarna. Att träna i bildernas egen upplösning, 1280, ger ingen mätbar vinst men kostar cirka 80 % längre träning, 6 GB mer VRAM och ungefär tre gånger så mycket räknearbete per bildruta, eftersom RF-DETR kör i modellens egen upplösning. Gå inte under 704 heller: 640 tappar både mAP och antal säkra detektioner. Lägg i stället arbetet på fler annoterade bildpar, för det är datasetet som begränsar resultatet.

## Underlag

Resultatfilerna ligger i `~/.xray-detector/eval/task-179` utanför repot: `results.json` med alla körningar och `runs/` med dataset, export, träningsmanifest och modell för varje körning. Skriptet som tog fram dem är `scripts/resolution_eval.py`.
