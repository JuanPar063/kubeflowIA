"""
services/kubernetes.py
-----------------------
Gestión de recursos de Kubernetes desde el backend:
  - Crear/eliminar el Secret del webhook de GitHub por usuario
  - Crear EventSource y Sensor de Argo Events por usuario
  - Consultar el estado de un Workflow en curso

Dependencias de entorno:
  GITHUB_WEBHOOK_SECRET → secreto HMAC compartido para todos los webhooks
  KUBECONFIG o InClusterConfig → acceso al cluster

Dependencias Python:
  kubernetes-client (pip install kubernetes)
"""

import os
from pathlib import Path

import yaml
from kubernetes import client as k8s_client
from kubernetes import config as k8s_config

# ── Cargar configuración de Kubernetes ────────────────────────────────────────
def _load_k8s():
    """Carga la config de k8s: in-cluster (producción) o kubeconfig (dev)."""
    try:
        k8s_config.load_incluster_config()
    except k8s_config.ConfigException:
        k8s_config.load_kube_config()


_TEMPLATES_DIR = Path(__file__).parent.parent.parent / "k8s" / "argo-events"


def _render_template(template_name: str, replacements: dict) -> str:
    """Sustituye los placeholders {{KEY}} en una plantilla YAML."""
    template_path = _TEMPLATES_DIR / template_name
    content = template_path.read_text(encoding="utf-8")
    for key, value in replacements.items():
        content = content.replace(f"{{{{{key}}}}}", value)
    return content


async def create_user_pipeline(user_id: str, github_owner: str, github_repo: str) -> None:
    """
    Crea en Kubernetes los recursos necesarios para el pipeline de un usuario:
      1. Secret con el webhook secret (para validar payloads de GitHub)
      2. EventSource de Argo Events
      3. Sensor de Argo Events

    Se llama una sola vez durante el registro del usuario.
    """
    _load_k8s()

    github_repo_url = f"https://github.com/{github_owner}/{github_repo}.git"
    webhook_secret  = os.environ["GITHUB_WEBHOOK_SECRET"]

    # 1. Crear Secret con el webhook secret
    _create_webhook_secret(user_id, webhook_secret)

    # 2. Crear EventSource
    _apply_argo_resource(
        "argo-events",
        "event-source.yaml",
        {
            "USER_ID": user_id,
        },
        group="argoproj.io",
        version="v1alpha1",
        plural="eventsources",
    )

    # 3. Crear Sensor
    _apply_argo_resource(
        "argo-events",
        "sensor.yaml",
        {
            "USER_ID": user_id,
            "GITHUB_REPO_URL": github_repo_url,
        },
        group="argoproj.io",
        version="v1alpha1",
        plural="sensors",
    )


def _create_webhook_secret(user_id: str, webhook_secret: str) -> None:
    """Crea el Secret de Kubernetes con el webhook secret del usuario."""
    _load_k8s()
    v1 = k8s_client.CoreV1Api()

    secret = k8s_client.V1Secret(
        metadata=k8s_client.V1ObjectMeta(
            name=f"github-webhook-secret-{user_id}",
            namespace="argo-events",
            labels={"ml-platform/user-id": user_id},
        ),
        string_data={"secret": webhook_secret},
    )

    try:
        v1.create_namespaced_secret("argo-events", secret)
    except k8s_client.ApiException as e:
        if e.status == 409:
            # Ya existe, actualizar
            v1.replace_namespaced_secret(
                f"github-webhook-secret-{user_id}", "argo-events", secret
            )
        else:
            raise


def _apply_argo_resource(
    namespace: str,
    template_name: str,
    replacements: dict,
    group: str,
    version: str,
    plural: str,
) -> None:
    """Aplica un recurso de Argo Events (CRD) renderizando la plantilla."""
    _load_k8s()
    rendered = _render_template(template_name, replacements)
    manifest = yaml.safe_load(rendered)

    custom_api = k8s_client.CustomObjectsApi()
    name = manifest["metadata"]["name"]

    try:
        custom_api.create_namespaced_custom_object(
            group=group,
            version=version,
            namespace=namespace,
            plural=plural,
            body=manifest,
        )
    except k8s_client.ApiException as e:
        if e.status == 409:
            custom_api.replace_namespaced_custom_object(
                group=group,
                version=version,
                namespace=namespace,
                plural=plural,
                name=name,
                body=manifest,
            )
        else:
            raise


async def get_workflow_status(user_id: str) -> dict | None:
    """
    Consulta el Workflow más reciente del usuario en el namespace "argo".
    Retorna un dict con {status, phase, started_at, finished_at} o None.
    """
    _load_k8s()
    custom_api = k8s_client.CustomObjectsApi()

    try:
        workflows = custom_api.list_namespaced_custom_object(
            group="argoproj.io",
            version="v1alpha1",
            namespace="argo",
            plural="workflows",
            label_selector=f"ml-platform/user-id={user_id}",
        )
    except k8s_client.ApiException:
        return None

    items = workflows.get("items", [])
    if not items:
        return None

    # El más reciente primero
    items.sort(
        key=lambda w: w.get("metadata", {}).get("creationTimestamp", ""),
        reverse=True,
    )
    latest = items[0]
    status = latest.get("status", {})

    return {
        "phase":       status.get("phase", "Unknown"),
        "started_at":  status.get("startedAt"),
        "finished_at": status.get("finishedAt"),
        "message":     status.get("message", ""),
    }


async def delete_user_pipeline(user_id: str) -> None:
    """
    Elimina el EventSource y Sensor del usuario.
    Útil si el usuario elimina su cuenta.
    """
    _load_k8s()
    custom_api = k8s_client.CustomObjectsApi()

    for plural, name in [
        ("eventsources", f"github-eventsource-{user_id}"),
        ("sensors",      f"github-sensor-{user_id}"),
    ]:
        try:
            custom_api.delete_namespaced_custom_object(
                group="argoproj.io",
                version="v1alpha1",
                namespace="argo-events",
                plural=plural,
                name=name,
            )
        except k8s_client.ApiException as e:
            if e.status != 404:
                raise
