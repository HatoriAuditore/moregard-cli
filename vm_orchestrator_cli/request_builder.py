from __future__ import annotations

from datetime import datetime


def default_request_id() -> str:
    return f"REQ-{datetime.now().strftime('%Y%m%d-%H%M%S')}"


def build_request_payload(
    *,
    request_id: str,
    requested_by: str,
    operation: str,
    datacenter: str,
    cluster: str,
    datastore: str,
    vm_folder: str,
    allow_unverified_ssl: bool,
    vm_name: str,
    template: str,
    network_name: str,
    ipv4_address: str,
    ipv4_network: int,
    ipv4_gateway: str,
    dns_servers: list[str],
    dns_suffixes: list[str],
    domain: str,
    cpu: int,
    ram_mb: int,
    root_disk_gb: int,
    ansible_enabled: bool,
    ansible_project_path: str | None,
    ansible_ref: str | None,
    ansible_limit: str | None,
    ansible_playbook: str | None,
    ansible_service_profiles: list[str] | None = None,
) -> dict:
    payload = {
        "request_id": request_id,
        "requested_by": requested_by,
        "operation": operation,
        "defaults": {
            "datacenter": datacenter,
            "cluster": cluster,
            "datastore": datastore,
            "vm_folder": vm_folder,
            "allow_unverified_ssl": allow_unverified_ssl,
        },
        "vms": [
            {
                "name": vm_name,
                "template": template,
                "network": {
                    "network": network_name,
                    "ipv4_address": ipv4_address,
                    "ipv4_network": ipv4_network,
                    "ipv4_gateway": ipv4_gateway,
                    "dns_server_list": dns_servers,
                    "dns_suffix_list": dns_suffixes,
                    "domain": domain,
                },
                "hardware": {
                    "cpu": cpu,
                    "ram_mb": ram_mb,
                    "root_disk_gb": root_disk_gb,
                },
            }
        ],
        "ansible": {
            "enabled": ansible_enabled,
            "project_path": ansible_project_path,
            "ref": ansible_ref,
            "limit": ansible_limit,
            "playbook": ansible_playbook,
            "service_profiles": ansible_service_profiles or [],
        },
    }
    return _drop_empty(payload)


def build_request_payload_for_vms(
    *,
    request_id: str,
    requested_by: str,
    operation: str,
    datacenter: str,
    cluster: str,
    datastore: str,
    vm_folder: str,
    allow_unverified_ssl: bool,
    vms: list[dict],
    ansible_enabled: bool,
    ansible_project_path: str | None,
    ansible_ref: str | None,
    ansible_limit: str | None,
    ansible_playbook: str | None,
    ansible_service_profiles: list[str] | None = None,
) -> dict:
    payload = {
        "request_id": request_id,
        "requested_by": requested_by,
        "operation": operation,
        "defaults": {
            "datacenter": datacenter,
            "cluster": cluster,
            "datastore": datastore,
            "vm_folder": vm_folder,
            "allow_unverified_ssl": allow_unverified_ssl,
        },
        "vms": vms,
        "ansible": {
            "enabled": ansible_enabled,
            "project_path": ansible_project_path,
            "ref": ansible_ref,
            "limit": ansible_limit,
            "playbook": ansible_playbook,
            "service_profiles": ansible_service_profiles or [],
        },
    }
    return _drop_empty(payload)


def _drop_empty(value):
    if isinstance(value, dict):
        cleaned = {}
        for key, inner in value.items():
            if inner is None:
                continue
            if isinstance(inner, str) and inner == "":
                continue
            cleaned[key] = _drop_empty(inner)
        return cleaned
    if isinstance(value, list):
        return [_drop_empty(item) for item in value]
    return value
