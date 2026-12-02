---
type: C4 Component
title: Datasetvy
status: stable
groma:
  id: dataset-view
  parent: gui-app
  code:
    - scanner: python
      file: xray_detector/ui/dataset_view.py
  group: Användargränssnitt
description: Bläddrar sparade bilder i datumsektioner med ett kort per bildpar.
---

Visar datasetet i en sektion per datum bilderna fångades, med datumet som rubrik. Inom sektionen är varje bildpar ett kort med bildparets tid, antal bilder och objekt samt de två bilderna; korten läggs efter varandra på samma rad och radbryts när raden är full. Ett klick markerar hela bildparet, dubbelklick öppnar det i Annotation och Ta bort markerade tar bort alla bilder i den med bekräftelsedialog; knappen visar hur många bilder som är markerade. Raden ovanför bilderna är en enda: filtren på klass, bildtyp och datumintervall samt väljaren Sortering står till vänster, och Ta bort markerade, vyens Inställningar och temaväxlaren står till höger. Sorteringen sparas i dataset/sort_order, med nyast först som default, och bygger om listan ur det redan lästa datasetet, som filtren, så ingen bild läses om från disk. Datasetets övriga knappar – Utöka med bildvariationer, Återställ till original, Exportera COCO, Exportera YOLO, Importera och Ta bort oanvända klasser – ligger i vyens inställningar, i ett kort som lånar vyns knappar medan dialogen är öppen; vyn äger knapparna och slår av dem medan ett export-, import- eller variationsjobb kör. Osparade bildpar från pending-kön ligger i en egen sektion överst, med rubriken Osparade bildpar, följer samma ordning och kan annoteras klart eller raderas. Exporten skriver datasetet till exports/ i en arbetstråd med upptagenindikatorn, och resultatet rapporteras i statusraden. Flödeslayouten ligger i ui/flow_layout.py och korten och tumnaglarna i ui/capture_card.py, som vyn importerar.

## Relationships

| Source | Target | Description | Technology |
| --- | --- | --- | --- |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/ui/busy_indicator.py](../../../../../../xray_detector/ui/busy_indicator.py) | Visar upptagenindikator | Qt-widget |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/ui/settings_dialog.py](../../../../../../xray_detector/ui/settings_dialog.py) | Öppnar vyens inställningar | Qt-widget |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/application/dataset_service.py](../../../../../../xray_detector/application/dataset_service.py) | Listar, raderar och exporterar datasetet | direkt anrop |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/application/background_task.py](../../../../../../xray_detector/application/background_task.py) | Läser datasetet och exporterar i bakgrunden | Qt-signaler |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/dataset/store.py](../../../../../../xray_detector/dataset/store.py) | Listar och raderar bilder | YOLO-txt + cv2.imread |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/infrastructure/dataset_store/store.py](../../../../../../xray_detector/infrastructure/dataset_store/store.py) | Listar och raderar bilder | direkt anrop |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/infrastructure/dataset_store/export.py](../../../../../../xray_detector/infrastructure/dataset_store/export.py) | Exporterar datasetet | direkt anrop |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/ui/flow_layout.py](../../../../../../xray_detector/ui/flow_layout.py) | Radbryter korten i datumsektionerna | Qt-layout |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/ui/variation_dialog.py](../../../../../../xray_detector/ui/variation_dialog.py) | Öppnar dialogen för syntetiska variationer | Qt-dialog |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/ui/image_utils.py](../../../../../../xray_detector/ui/image_utils.py) | Konverterar tumnaglarna från BGR till QImage | cv2 + QImage |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/ui/theme_toggle.py](../../../../../../xray_detector/ui/theme_toggle.py) | Visar temaväxlaren | Qt-widget |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/infrastructure/dataset_store/pending.py](../../../../../../xray_detector/infrastructure/dataset_store/pending.py) | Läser och rensar osparade bildpar | direkt anrop |
| [xray_detector/ui/dataset_view.py](../../../../../../xray_detector/ui/dataset_view.py) | [xray_detector/ui/capture_card.py](../../../../../../xray_detector/ui/capture_card.py) | Bygger kort och tumnaglar för bildparen | Qt-widget |
