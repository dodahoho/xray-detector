"""Träningsprocessens manifest och tillstånd (TASK-182)."""

import json
import sys

import pytest


class _Reporter:
    """Rapportör som bara bokför att den stoppats."""

    def __init__(self, order: list) -> None:
        self.order = order

    def stop(self) -> None:
        self.order.append("stop")

    def join(self, timeout=None) -> None:
        self.order.append("join")


def _run_main(monkeypatch, tmp_path, *extra: str) -> None:
    from xray_detector.infrastructure.training import train_task

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "train_task",
            "--dataset",
            str(tmp_path / "data.yaml"),
            "--weights",
            "yolo26n.pt",
            "--output",
            str(tmp_path / "out"),
            "--epochs",
            "1",
            "--device",
            "cpu",
            *extra,
        ],
    )
    train_task.main()


def test_the_manifest_reads_rfdetr_metrics_as_fallback(tmp_path):
    """RF-DETR:s manifest läser metrics.csv, inte YOLO:s results.csv (TASK-182)."""
    from xray_detector.infrastructure.training.train_task import (
        TrainArgs,
        _RunState,
        _write_manifest,
    )

    run_dir = tmp_path / "korning"
    weights = run_dir / "rfdetr" / "checkpoint_best_total.pth"
    weights.parent.mkdir(parents=True)
    weights.write_bytes(b"vikter")
    (run_dir / "rfdetr" / "metrics.csv").write_text(
        "epoch,val/mAP_50_95\n1,0.42\n", encoding="utf-8"
    )
    args = TrainArgs(
        family="rfdetr",
        weights="rfdetr-small",
        output_path=run_dir,
        dataset=str(tmp_path / "dataset"),
        epochs=1,
        imgsz=640,
        batch=1,
        device="cpu",
    )

    _write_manifest(args, run_dir, _RunState())

    manifest = json.loads(
        (run_dir / "training_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["metrics"]["val/mAP_50_95"] == 0.42


def test_main_saves_the_resolved_device(monkeypatch, tmp_path):
    """Manifestet sparar enheten som faktiskt användes, inte den begärda (TASK-182)."""
    from xray_detector.infrastructure.training import train_task

    captured = {}
    monkeypatch.setattr(train_task, "resolve_device", lambda requested: "cuda:0")
    monkeypatch.setattr(train_task, "_start_reporter", lambda *args: _Reporter([]))
    monkeypatch.setattr(train_task, "_train_yolo", lambda args, device, progress: None)
    monkeypatch.setattr(
        train_task,
        "_write_manifest",
        lambda args, run_dir, state: captured.setdefault("device", args.device),
    )

    _run_main(monkeypatch, tmp_path)

    assert captured["device"] == "cuda:0"


def test_the_failure_state_is_set_after_the_reporter_stops(monkeypatch, tmp_path):
    """Rapportören ska inte kunna skriva ett manifest med halvt fel-tillstånd (TASK-182)."""
    from xray_detector.infrastructure.training import train_task

    order: list = []
    monkeypatch.setattr(
        train_task, "_start_reporter", lambda *args: _Reporter(order)
    )

    def failing(*_args):
        raise RuntimeError("krasch")

    monkeypatch.setattr(train_task, "_train_yolo", failing)
    monkeypatch.setattr(
        train_task,
        "_write_manifest",
        lambda args, run_dir, state: order.append(("manifest", state.status)),
    )

    with pytest.raises(RuntimeError):
        _run_main(monkeypatch, tmp_path)

    assert order == ["stop", "join", ("manifest", "aborted")]
