"""
validator.py
------------
Valida que un notebook de Jupyter contenga todos los tags obligatorios
definidos en el contrato con el usuario.

Uso:
    python validator.py <ruta_al_notebook.ipynb>

Tags obligatorios:
    parameters, preprocess, process, train, evaluate, save-model

Exit code:
    0 → todos los tags están presentes
    1 → faltan uno o más tags (imprime cuáles)

Los tags se detectan en los metadatos de cada celda:
    cell["metadata"]["tags"] = ["train"]
"""

import json
import sys
from pathlib import Path

REQUIRED_TAGS = {"parameters", "preprocess", "process", "train", "evaluate", "save-model"}


def _get_cell_tags(cell: dict) -> set[str]:
    """Extrae los tags de los metadatos de una celda."""
    metadata = cell.get("metadata", {})
    tags = metadata.get("tags", [])
    return set(tags)


def validate_notebook(notebook_path: str) -> tuple[bool, set[str]]:
    """
    Valida el notebook.

    Returns:
        (ok, missing_tags)
        ok           → True si el notebook es válido
        missing_tags → conjunto de tags que faltan (vacío si ok=True)
    """
    path = Path(notebook_path)
    if not path.exists():
        print(f"[validator] ERROR: No se encontró el notebook: {notebook_path}", file=sys.stderr)
        sys.exit(1)

    try:
        with open(path, "r", encoding="utf-8") as f:
            nb = json.load(f)
    except json.JSONDecodeError as e:
        print(f"[validator] ERROR: JSON inválido en el notebook: {e}", file=sys.stderr)
        sys.exit(1)

    cells = nb.get("cells", [])
    found_tags: set[str] = set()

    for cell in cells:
        cell_tags = _get_cell_tags(cell)
        found_tags.update(cell_tags)

    missing = REQUIRED_TAGS - found_tags
    return len(missing) == 0, missing


def main():
    if len(sys.argv) < 2:
        print("Uso: python validator.py <notebook.ipynb>", file=sys.stderr)
        sys.exit(1)

    notebook_path = sys.argv[1]
    ok, missing = validate_notebook(notebook_path)

    if ok:
        print(f"[validator] OK: Todos los tags obligatorios están presentes: {sorted(REQUIRED_TAGS)}")
    else:
        print(
            f"[validator] ERROR: Faltan los siguientes tags obligatorios: {sorted(missing)}\n"
            f"  Tags requeridos: {sorted(REQUIRED_TAGS)}\n"
            f"  Agrega las celdas con estos tags en tu notebook.ipynb y vuelve a hacer push."
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
