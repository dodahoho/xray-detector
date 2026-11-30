---
type: C4 Component
title: Stream panel
status: stable
groma:
  id: stream-panel
  parent: gui-app
  code:
    - scanner: python
      file: xray_detector/ui/stream_panel.py
description: Videopanel med källväljare, overlay och återanslutning, plus resursmätaren.
---

StreamPanel äger en videoström: källväljare för UVC-enhet eller videofil (den ligger i detektionsvyns inställningar och panelen håller den gömd mellan gångerna, TASK-202), upplösning och pixelformat, bildrutan med detektionsoverlay och klassmärken, och återanslutningen när källan tappas. Bildytan hämtar sin bakgrund ur appens palett, så videofönstret följer ljust och mörkt tema; beskedet som visas i stället för bilden sätter bara textfärgen i widgetens palett, eftersom en stilmall låser paletten. ResourceMeter visar en resurs som etikett, stapel och värde, och draw_detections ritar ruta och etikett för varje detektion. Panelerna låg tidigare i detection_view.py.

## Relationships

| Source | Target | Description | Technology |
| --- | --- | --- | --- |
| [xray_detector/ui/stream_panel.py](../../../../../../xray_detector/ui/stream_panel.py) | [xray_detector/ui/image_utils.py](../../../../../../xray_detector/ui/image_utils.py) | Konverterar ramarna från BGR till QImage | cv2 + QImage |
