"""
detector.py
-----------
Detecta el framework ML usado en un notebook de Jupyter.

Uso:
    python detector.py <ruta_al_notebook.ipynb>

Salida (stdout, una línea cada una):
    framework: "sklearn" o "pytorch"
    image:     imagen Docker correspondiente

Exit code:
    0 → detección exitosa
    1 → error (notebook no encontrado, JSON inválido, etc.)

La imagen Docker se imprime con el prefijo IMAGE= para que el
workflow de Argo la pueda parsear fácilmente con scripts de shell.
"""

import json
import sys
from pathlib import Path

# ── Configuración de imágenes ──────────────────────────────────────────────────
DOCKER_REGISTRY = "tudockerhub"

IMAGES = {
    "pytorch": f"{DOCKER_REGISTRY}/runner-pytorch:latest",
    "sklearn": f"{DOCKER_REGISTRY}/runner-sklearn:latest",
}

# Patrones que identifican PyTorch en el código de una celda
PYTORCH_PATTERNS = [
    "import torch",
    "from torch",
    "import torchvision",
    "from torchvision",
    "torch.nn",
    "torch.optim",
]


def _extract_source(cell: dict) -> str:
    """Extrae el código fuente de una celda como string."""
    source = cell.get("source", [])
    if isinstance(source, list):
        return "".join(source)
    return str(source)


def detect_framework(notebook_path: str) -> tuple[str, str]:
    """
    Lee el notebook y determina el framework.

    Returns:
        (framework, image) donde framework es "pytorch" o "sklearn"
    """
    path = Path(notebook_path)
    if not path.exists():
        print(f"[detector] ERROR: No se encontró el notebook: {notebook_path}", file=sys.stderr)
        sys.exit(1)

    try:
        with open(path, "r", encoding="utf-8") as f:
            nb = json.load(f)
    except json.JSONDecodeError as e:
        print(f"[detector] ERROR: JSON inválido en el notebook: {e}", file=sys.stderr)
        sys.exit(1)

    cells = nb.get("cells", [])
    if not cells:
        print("[detector] ADVERTENCIA: El notebook no tiene celdas.", file=sys.stderr)

    for cell in cells:
        if cell.get("cell_type") != "code":
            continue
        source = _extract_source(cell).lower()
        for pattern in PYTORCH_PATTERNS:
            if pattern.lower() in source:
                return "pytorch", IMAGES["pytorch"]

    # Si no encontramos PyTorch, asumimos sklearn
    return "sklearn", IMAGES["sklearn"]


def main():
    if len(sys.argv) < 2:
        print("Uso: python detector.py <notebook.ipynb>", file=sys.stderr)
        sys.exit(1)

    notebook_path = sys.argv[1]
    framework, image = detect_framework(notebook_path)

    print(f"FRAMEWORK={framework}")
    print(f"IMAGE={image}")
    print(f"[detector] Framework detectado: {framework}", file=sys.stderr)
    print(f"[detector] Imagen a usar: {image}", file=sys.stderr)


if __name__ == "__main__":
    main()
