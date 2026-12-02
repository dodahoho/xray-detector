---
type: C4 Component
title: Annoteringsvy
status: stable
groma:
  id: annotation-view
  parent: gui-app
  code:
    - scanner: python
      file: xray_detector/ui/annotation_view.py
  group: Användargränssnitt
description: Ritar och redigerar rektanglar med klass på frusna bilder.
---

Två AnnotationCanvas med handritad markering: ritning genom drag, flytt/storleksändring med riktade markörer, Delete-tangent, klasshantering (+/−) och sparning till dataset. Rektangeln får klass från komboboxen; rader utan klass får "objekt". Spara till dataset är avstängt när bilderna redan ligger i datasetet, tills en ändring är gjord, så ett klick utan ändring inte skapar dubbletter; ett nytt bildpar kan sparas direkt.

## Relationships

| Source | Target | Description | Technology |
| --- | --- | --- | --- |
| [xray_detector/ui/annotation_view.py](../../../../../../xray_detector/ui/annotation_view.py) | [xray_detector/dataset/store.py](../../../../../../xray_detector/dataset/store.py) | Sparar annoterade bilder | direkt anrop (add_samples) |
| [xray_detector/ui/annotation_view.py](../../../../../../xray_detector/ui/annotation_view.py) | [xray_detector/application/dataset_service.py](../../../../../../xray_detector/application/dataset_service.py) | Sparar annoterade bilder | direkt anrop |
| [xray_detector/ui/annotation_view.py](../../../../../../xray_detector/ui/annotation_view.py) | [xray_detector/ui/busy_indicator.py](../../../../../../xray_detector/ui/busy_indicator.py) | Visar upptagenindikator | Qt-widget |
| [xray_detector/ui/annotation_view.py](../../../../../../xray_detector/ui/annotation_view.py) | [xray_detector/application/background_task.py](../../../../../../xray_detector/application/background_task.py) | Sparar datasetet i bakgrunden | Qt-signaler |
| [xray_detector/ui/annotation_view.py](../../../../../../xray_detector/ui/annotation_view.py) | [xray_detector/ui/settings_dialog.py](../../../../../../xray_detector/ui/settings_dialog.py) | Öppnar vyens inställningar | Qt-widget |
| [xray_detector/ui/annotation_view.py](../../../../../../xray_detector/ui/annotation_view.py) | [xray_detector/infrastructure/dataset_store/store.py](../../../../../../xray_detector/infrastructure/dataset_store/store.py) | Sparar annoterade bilder | direkt anrop (add_samples) |
| [xray_detector/ui/annotation_view.py](../../../../../../xray_detector/ui/annotation_view.py) | [xray_detector/ui/image_utils.py](../../../../../../xray_detector/ui/image_utils.py) | Konverterar bilderna från BGR till QImage | cv2 + QImage |
| [xray_detector/ui/annotation_view.py](../../../../../../xray_detector/ui/annotation_view.py) | [xray_detector/ui/theme_toggle.py](../../../../../../xray_detector/ui/theme_toggle.py) | Visar temaväxlaren | Qt-widget |
| [xray_detector/ui/annotation_view.py](../../../../../../xray_detector/ui/annotation_view.py) | [xray_detector/infrastructure/dataset_store/pending.py](../../../../../../xray_detector/infrastructure/dataset_store/pending.py) | Läser och rensar osparade bildpar | direkt anrop |
