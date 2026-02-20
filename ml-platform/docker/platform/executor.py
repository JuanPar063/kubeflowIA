"""
executor.py
-----------
Ejecuta una etapa específica del pipeline sobre el notebook del usuario.

La estrategia es "acumulativa": cada stage ejecuta todas las celdas
desde el principio del notebook hasta incluir el stage solicitado.
Esto evita que los stages intermedios fallen por variables no definidas.

Orden de acumulación:
    preprocess  → parameters + preprocess
    process     → parameters + preprocess + process
    train       → parameters + preprocess + process + train
    evaluate    → parameters + preprocess + process + train + evaluate
    save-model  → parameters + preprocess + process + train + evaluate + save-model

Uso:
    python executor.py \\
        --notebook  /workspace/notebook.ipynb \\
        --stage     train \\
        --user-id   user_abc123 \\
        --params    '{"epochs": 5, "learning_rate": 0.001, "test_size": 0.2}'

Dependencias de entorno (para MinIO):
    MINIO_ENDPOINT, MINIO_USER, MINIO_PASSWORD

Exit code:
    0 → etapa ejecutada con éxito
    1 → error en Papermill o en la subida a MinIO
"""

import argparse
import copy
import json
import os
import sys
import tempfile
from pathlib import Path

import nbformat
import papermill as pm

# Añadimos el directorio actual para importar minio_client
sys.path.insert(0, str(Path(__file__).parent))
import minio_client as mc

# ── Orden acumulativo de stages ────────────────────────────────────────────────
STAGE_ORDER = ["parameters", "preprocess", "process", "train", "evaluate", "save-model"]


def _get_cell_tags(cell) -> list[str]:
    return cell.get("metadata", {}).get("tags", [])


def _build_partial_notebook(nb: dict, target_stage: str) -> dict:
    """
    Construye un notebook parcial con las celdas acumuladas hasta target_stage.

    La celda 'parameters' siempre se incluye (Papermill la necesita para
    inyectar parámetros).
    Las celdas sin tags se incluyen si están ENTRE dos celdas de stages activos.
    """
    if target_stage not in STAGE_ORDER:
        print(f"[executor] ERROR: Stage desconocido: {target_stage}", file=sys.stderr)
        print(f"  Stages válidos: {STAGE_ORDER}", file=sys.stderr)
        sys.exit(1)

    # Índice hasta el que acumulamos (inclusive)
    target_idx = STAGE_ORDER.index(target_stage)
    active_stages = set(STAGE_ORDER[: target_idx + 1])

    partial_nb = copy.deepcopy(nb)
    selected_cells = []
    in_active_block = False

    for cell in nb.get("cells", []):
        tags = set(_get_cell_tags(cell))

        # Celdas con tags: incluir solo si el tag está en los stages activos
        if tags:
            if tags & active_stages:
                selected_cells.append(copy.deepcopy(cell))
                in_active_block = True
            else:
                in_active_block = False
        else:
            # Celdas sin tags: incluir si estamos dentro de un bloque activo
            # (helpers, imports, etc. que viven entre celdas etiquetadas)
            if in_active_block:
                selected_cells.append(copy.deepcopy(cell))

    partial_nb["cells"] = selected_cells
    return partial_nb


def run_stage(notebook_path: str, stage: str, user_id: str, params: dict) -> None:
    """
    1. Lee el notebook original.
    2. Construye el notebook parcial para el stage.
    3. Ejecuta con Papermill.
    4. Sube el notebook output a MinIO.
    """
    nb_path = Path(notebook_path)
    if not nb_path.exists():
        print(f"[executor] ERROR: Notebook no encontrado: {notebook_path}", file=sys.stderr)
        sys.exit(1)

    # Leer notebook original
    with open(nb_path, "r", encoding="utf-8") as f:
        nb = nbformat.read(f, as_version=4)

    # Construir notebook parcial
    partial_nb = _build_partial_notebook(dict(nb), stage)

    with tempfile.TemporaryDirectory() as tmpdir:
        partial_path = os.path.join(tmpdir, f"partial_{stage}.ipynb")
        output_path  = os.path.join(tmpdir, f"output_{stage}.ipynb")

        # Guardar notebook parcial
        with open(partial_path, "w", encoding="utf-8") as f:
            nbformat.write(nbformat.from_dict(partial_nb), f)

        print(f"[executor] Ejecutando stage '{stage}' con params: {params}", file=sys.stderr)

        # Asegurar que /outputs exista dentro del contenedor runner
        os.makedirs("/outputs/model", exist_ok=True)
        os.makedirs("/outputs/metrics", exist_ok=True)

        try:
            pm.execute_notebook(
                partial_path,
                output_path,
                parameters=params,
                kernel_name="python3",
                progress_bar=False,
                report_mode=False,
            )
        except pm.PapermillExecutionError as e:
            print(f"[executor] ERROR en Papermill durante stage '{stage}':", file=sys.stderr)
            print(f"  Celda: {e.cell_index}", file=sys.stderr)
            print(f"  Error: {e.ename}: {e.evalue}", file=sys.stderr)
            sys.exit(1)
        except Exception as e:
            print(f"[executor] ERROR inesperado durante stage '{stage}': {e}", file=sys.stderr)
            sys.exit(1)

        print(f"[executor] Stage '{stage}' completado con éxito.", file=sys.stderr)

        # Subir notebook output a MinIO
        try:
            mc.upload_output(user_id, stage, output_path)
        except Exception as e:
            print(f"[executor] ERROR al subir output a MinIO: {e}", file=sys.stderr)
            sys.exit(1)

        # Si es save-model, subir también el modelo a MinIO
        if stage == "save-model":
            _upload_model_artifacts(user_id)


def _upload_model_artifacts(user_id: str) -> None:
    """Busca model.pkl o model.pt en /outputs/model/ y los sube a MinIO."""
    model_dir = Path("/outputs/model")
    model_files = list(model_dir.glob("model.pkl")) + list(model_dir.glob("model.pt"))

    if not model_files:
        print(
            "[executor] ERROR: No se encontró model.pkl ni model.pt en /outputs/model/",
            file=sys.stderr,
        )
        sys.exit(1)

    for model_file in model_files:
        try:
            mc.upload_model(user_id, str(model_file))
        except Exception as e:
            print(f"[executor] ERROR al subir el modelo a MinIO: {e}", file=sys.stderr)
            sys.exit(1)

    # Subir métricas si existen
    metrics_file = Path("/outputs/metrics/metrics.json")
    if metrics_file.exists():
        try:
            mc.upload_metrics(user_id, str(metrics_file))
        except Exception as e:
            print(f"[executor] ADVERTENCIA: No se pudieron subir las métricas: {e}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description="Ejecuta un stage del pipeline ML.")
    parser.add_argument("--notebook",  required=True, help="Ruta al notebook.ipynb")
    parser.add_argument("--stage",     required=True, help="Stage a ejecutar (preprocess|process|train|evaluate|save-model)")
    parser.add_argument("--user-id",   required=True, help="ID del usuario (para MinIO)")
    parser.add_argument("--params",    required=False, default="{}", help="JSON con parámetros del pipeline")
    args = parser.parse_args()

    try:
        params = json.loads(args.params)
    except json.JSONDecodeError as e:
        print(f"[executor] ERROR: --params no es JSON válido: {e}", file=sys.stderr)
        sys.exit(1)

    run_stage(
        notebook_path=args.notebook,
        stage=args.stage,
        user_id=args.user_id,
        params=params,
    )


if __name__ == "__main__":
    main()
