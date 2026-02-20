"""
metrics_reader.py
-----------------
Lee el archivo metrics.json generado por la celda 'evaluate' del notebook
y lo compara contra los umbrales definidos en mlops.yaml.

Uso:
    python metrics_reader.py \\
        --metrics  /outputs/metrics/metrics.json \\
        --config   /workspace/mlops.yaml

Exit code:
    0 → todas las métricas superan sus umbrales
    1 → una o más métricas no alcanzan el umbral mínimo

Formato esperado de metrics.json:
    {"accuracy": 0.91, "f1_score": 0.87}

Formato del bloque de umbrales en mlops.yaml (stage evaluation):
    pipeline:
      stages:
        - name: evaluation
          thresholds:
            accuracy: 0.70
            f1_score: 0.65
"""

import argparse
import json
import sys
from pathlib import Path

import yaml


def _load_metrics(metrics_path: str) -> dict:
    path = Path(metrics_path)
    if not path.exists():
        print(
            f"[metrics_reader] ERROR: No se encontró metrics.json en: {metrics_path}\n"
            "  Asegúrate de que la celda 'evaluate' guarde métricas en "
            "/outputs/metrics/metrics.json",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        with open(path, "r", encoding="utf-8") as f:
            metrics = json.load(f)
    except json.JSONDecodeError as e:
        print(f"[metrics_reader] ERROR: metrics.json no es JSON válido: {e}", file=sys.stderr)
        sys.exit(1)

    return metrics


def _load_thresholds(config_path: str) -> dict:
    """
    Extrae el bloque 'thresholds' del stage 'evaluation' en mlops.yaml.
    Retorna {} si no hay umbrales definidos (el check se omite).
    """
    path = Path(config_path)
    if not path.exists():
        print(f"[metrics_reader] ADVERTENCIA: No se encontró mlops.yaml en: {config_path}", file=sys.stderr)
        return {}

    try:
        with open(path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
    except yaml.YAMLError as e:
        print(f"[metrics_reader] ERROR: mlops.yaml no es YAML válido: {e}", file=sys.stderr)
        sys.exit(1)

    stages = config.get("pipeline", {}).get("stages", [])
    for stage in stages:
        if stage.get("name") == "evaluation":
            return stage.get("thresholds", {})

    return {}


def check_metrics(metrics: dict, thresholds: dict) -> tuple[bool, list[str]]:
    """
    Compara cada métrica con su umbral.

    Returns:
        (all_pass, failures)
        all_pass → True si todas las métricas superan el umbral
        failures → lista de strings describiendo las fallas
    """
    if not thresholds:
        print("[metrics_reader] No se definieron umbrales. Saltando validación.", file=sys.stderr)
        return True, []

    failures = []
    for metric_name, threshold_value in thresholds.items():
        actual_value = metrics.get(metric_name)

        if actual_value is None:
            failures.append(
                f"  {metric_name}: no encontrada en metrics.json (umbral: {threshold_value})"
            )
            continue

        if actual_value < threshold_value:
            failures.append(
                f"  {metric_name}: {actual_value:.4f} < {threshold_value} (umbral mínimo)"
            )
        else:
            print(
                f"[metrics_reader] OK  {metric_name}: {actual_value:.4f} >= {threshold_value}",
                file=sys.stderr,
            )

    return len(failures) == 0, failures


def main():
    parser = argparse.ArgumentParser(description="Valida métricas contra umbrales del mlops.yaml")
    parser.add_argument("--metrics", required=True, help="Ruta a metrics.json")
    parser.add_argument("--config",  required=True, help="Ruta a mlops.yaml")
    args = parser.parse_args()

    metrics    = _load_metrics(args.metrics)
    thresholds = _load_thresholds(args.config)

    print(f"[metrics_reader] Métricas obtenidas: {json.dumps(metrics, indent=2)}", file=sys.stderr)
    print(f"[metrics_reader] Umbrales requeridos: {json.dumps(thresholds, indent=2)}", file=sys.stderr)

    all_pass, failures = check_metrics(metrics, thresholds)

    if all_pass:
        print("[metrics_reader] PASS: Todas las métricas superan los umbrales definidos.")
        # Escribir métricas en stdout como JSON para que Argo las pueda capturar
        print(json.dumps(metrics))
    else:
        print("[metrics_reader] FAIL: Las siguientes métricas no alcanzan el umbral mínimo:")
        for failure in failures:
            print(failure)
        print(
            "\n  El modelo no fue desplegado. Revisa tu notebook y ajusta el entrenamiento."
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
