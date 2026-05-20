from __future__ import annotations

import getpass
from ipaddress import IPv4Address

from .request_builder import build_request_payload_for_vms, default_request_id

DEFAULT_REQUEST_DEFAULTS = {
    "datacenter": "DC1",
    "cluster": "ClusterA",
    "datastore": "Datastore01",
    "vm_folder": "ManagedVMs",
    "allow_unverified_ssl": True,
}

DEFAULT_VM_DEFAULTS = {
    "template": "linux-template",
    "domain": "example.test",
    "network": "VLAN100",
    "ipv4_network": 24,
    "ipv4_gateway": "192.0.2.1",
    "dns_servers": ["192.0.2.53", "192.0.2.54"],
    "cpu": 2,
    "ram_mb": 2048,
    "root_disk_gb": 20,
}

DEFAULT_ANSIBLE_DEFAULTS = {
    "project_path": "example/ansible-demo",
    "ref": "main",
    "playbook": "playbooks/bootstrap_linux.yml",
}

KNOWN_SERVICE_PROFILES = ["nginx", "ftp"]


def build_request_interactively(vm_name: str | None = None, environment_defaults: dict | None = None) -> dict:
    print("Build VM provisioning request")
    print("")

    request_defaults, vm_defaults, ansible_defaults = _resolve_defaults(environment_defaults)
    customize_defaults = _ask_bool("Do you want to change default setup", default=False)

    request_id = default_request_id()
    requested_by = getpass.getuser()
    operation = "plan"
    defaults = request_defaults

    if customize_defaults:
        request_id = _ask("Request ID", default=request_id)
        requested_by = _ask("Requested by", default=requested_by)
        apply_now = _ask_bool(
            "Do you want to make changes now? (they will be applied after the integration flow finishes)",
            default=False,
        )
        operation = "apply" if apply_now else "plan"
        defaults = {
            "datacenter": _ask("Default datacenter", default=defaults["datacenter"]),
            "cluster": _ask("Default cluster", default=defaults["cluster"]),
            "datastore": _ask("Default datastore", default=defaults["datastore"]),
            "vm_folder": _ask("Default VM folder", default=defaults["vm_folder"]),
            "allow_unverified_ssl": _ask_bool("Allow unverified SSL", default=defaults["allow_unverified_ssl"]),
        }
    else:
        _print_active_defaults(defaults, vm_defaults, ansible_defaults)

    vms = []
    while True:
        prefilled_name = vm_name if not vms else None
        vms.append(_build_vm(vm_defaults, prefilled_name=prefilled_name, customize_defaults=customize_defaults))
        if not _ask_bool("Add another VM", default=False):
            break

    ansible_enabled = _ask_bool("Enable Ansible after Terraform", default=True)
    ansible = {
        "enabled": ansible_enabled,
        "project_path": None,
        "ref": None,
        "limit": None,
        "playbook": None,
        "service_profiles": [],
    }
    if ansible_enabled:
        default_limit = ",".join(vm["name"] for vm in vms)
        ansible = {
            "enabled": True,
            "project_path": ansible_defaults["project_path"],
            "ref": ansible_defaults["ref"],
            "limit": default_limit,
            "playbook": ansible_defaults["playbook"],
            "service_profiles": [],
        }
        if customize_defaults or _ask_bool("Do you want to change Ansible defaults", default=False):
            ansible["project_path"] = _ask("Ansible project path", default=ansible["project_path"])
            ansible["ref"] = _ask("Ansible ref", default=ansible["ref"])
            ansible["limit"] = _ask("Ansible limit", default=ansible["limit"])
            ansible["playbook"] = _ask("Ansible playbook", default=ansible["playbook"])
        if _ask_bool("Do you want to install service profiles", default=False):
            print(f"Available service profiles: {', '.join(KNOWN_SERVICE_PROFILES)}")
            ansible["service_profiles"] = _ask_csv("Service profiles (comma separated)", default=[])

    return build_request_payload_for_vms(
        request_id=request_id,
        requested_by=requested_by,
        operation=operation,
        datacenter=defaults["datacenter"],
        cluster=defaults["cluster"],
        datastore=defaults["datastore"],
        vm_folder=defaults["vm_folder"],
        allow_unverified_ssl=defaults["allow_unverified_ssl"],
        vms=vms,
        ansible_enabled=bool(ansible["enabled"]),
        ansible_project_path=ansible.get("project_path"),
        ansible_ref=ansible.get("ref"),
        ansible_limit=ansible.get("limit"),
        ansible_playbook=ansible.get("playbook"),
        ansible_service_profiles=ansible.get("service_profiles", []),
    )


def build_multiple_request_interactively(environment_defaults: dict | None = None) -> dict:
    print("Build multi-VM provisioning request")
    print("")

    request_defaults, vm_defaults, ansible_defaults = _resolve_defaults(environment_defaults)
    customize_defaults = _ask_bool("Do you want to change default setup", default=False)

    request_id = default_request_id()
    requested_by = getpass.getuser()
    operation = "plan"
    defaults = request_defaults

    if customize_defaults:
        request_id = _ask("Request ID", default=request_id)
        requested_by = _ask("Requested by", default=requested_by)
        apply_now = _ask_bool(
            "Do you want to make changes now? (they will be applied after the integration flow finishes)",
            default=False,
        )
        operation = "apply" if apply_now else "plan"
        defaults = {
            "datacenter": _ask("Default datacenter", default=defaults["datacenter"]),
            "cluster": _ask("Default cluster", default=defaults["cluster"]),
            "datastore": _ask("Default datastore", default=defaults["datastore"]),
            "vm_folder": _ask("Default VM folder", default=defaults["vm_folder"]),
            "allow_unverified_ssl": _ask_bool("Allow unverified SSL", default=defaults["allow_unverified_ssl"]),
        }
    else:
        _print_active_defaults(defaults, vm_defaults, ansible_defaults)

    print("")
    print("Multiply settings")
    count = _ask_int("How many VMs", default=3)
    name_prefix = _ask("VM name prefix", default="vm-example-")
    start_index = _ask_int("Starting index", default=1)
    starting_ip = _ask("Starting IPv4 address", default="192.0.2.10")

    domain = vm_defaults["domain"]
    template = vm_defaults["template"]
    network_name = _ask("Port group / network", default=vm_defaults["network"])
    ipv4_network = vm_defaults["ipv4_network"]
    ipv4_gateway = _ask("IPv4 gateway", default=vm_defaults["ipv4_gateway"])
    dns_servers = list(vm_defaults["dns_servers"])
    dns_suffixes = [domain]
    cpu = vm_defaults["cpu"]
    ram_mb = vm_defaults["ram_mb"]
    root_disk_gb = vm_defaults["root_disk_gb"]

    if customize_defaults:
        domain = _ask("Domain", default=domain)
        template = _ask("Template", default=template)
        network_name = _ask("Port group / network", default=network_name)
        ipv4_network = _ask_int("IPv4 prefix length", default=ipv4_network)
        ipv4_gateway = _ask("IPv4 gateway", default=ipv4_gateway)
        dns_servers = _ask_csv("DNS servers", default=dns_servers)
        dns_suffixes = _ask_csv("DNS suffixes", default=[domain])
        cpu = _ask_int("CPU", default=cpu)
        ram_mb = _ask_int("RAM MB", default=ram_mb)
        root_disk_gb = _ask_int("Root disk GB", default=root_disk_gb)

    vm_names = [f"{name_prefix}{index:02d}" for index in range(start_index, start_index + count)]
    ip_addresses = _expand_ip_range(starting_ip, count)

    print("")
    print("Planned VMs:")
    for vm_name, ip_address in zip(vm_names, ip_addresses):
        print(f"  - {vm_name} -> {ip_address}")

    ansible_enabled = _ask_bool("Enable Ansible after Terraform", default=True)
    ansible = {
        "enabled": ansible_enabled,
        "project_path": None,
        "ref": None,
        "limit": None,
        "playbook": None,
        "service_profiles": [],
    }
    if ansible_enabled:
        default_limit = ",".join(vm_names)
        ansible = {
            "enabled": True,
            "project_path": ansible_defaults["project_path"],
            "ref": ansible_defaults["ref"],
            "limit": default_limit,
            "playbook": ansible_defaults["playbook"],
            "service_profiles": [],
        }
        if customize_defaults or _ask_bool("Do you want to change Ansible defaults", default=False):
            ansible["project_path"] = _ask("Ansible project path", default=ansible["project_path"])
            ansible["ref"] = _ask("Ansible ref", default=ansible["ref"])
            ansible["limit"] = _ask("Ansible limit", default=ansible["limit"])
            ansible["playbook"] = _ask("Ansible playbook", default=ansible["playbook"])
        if _ask_bool("Do you want to install service profiles", default=False):
            print(f"Available service profiles: {', '.join(KNOWN_SERVICE_PROFILES)}")
            ansible["service_profiles"] = _ask_csv("Service profiles (comma separated)", default=[])

    vms = []
    for vm_name, ip_address in zip(vm_names, ip_addresses):
        vms.append(
            {
                "name": vm_name,
                "template": template,
                "network": {
                    "network": network_name,
                    "ipv4_address": ip_address,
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
        )

    return build_request_payload_for_vms(
        request_id=request_id,
        requested_by=requested_by,
        operation=operation,
        datacenter=defaults["datacenter"],
        cluster=defaults["cluster"],
        datastore=defaults["datastore"],
        vm_folder=defaults["vm_folder"],
        allow_unverified_ssl=defaults["allow_unverified_ssl"],
        vms=vms,
        ansible_enabled=bool(ansible["enabled"]),
        ansible_project_path=ansible.get("project_path"),
        ansible_ref=ansible.get("ref"),
        ansible_limit=ansible.get("limit"),
        ansible_playbook=ansible.get("playbook"),
        ansible_service_profiles=ansible.get("service_profiles", []),
    )


def _build_vm(vm_defaults: dict, prefilled_name: str | None = None, customize_defaults: bool = False) -> dict:
    print("")
    print("VM definition")

    name = prefilled_name or _ask("VM name")
    domain = vm_defaults["domain"]
    template = vm_defaults["template"]
    network_name = _ask("Port group / network", default=vm_defaults["network"])
    ipv4_address = _ask("IPv4 address")
    ipv4_network = vm_defaults["ipv4_network"]
    ipv4_gateway = _ask("IPv4 gateway", default=vm_defaults["ipv4_gateway"])
    dns_servers = list(vm_defaults["dns_servers"])
    dns_suffixes = [domain]
    cpu = vm_defaults["cpu"]
    ram_mb = vm_defaults["ram_mb"]
    root_disk_gb = vm_defaults["root_disk_gb"]

    if customize_defaults:
        domain = _ask("Domain", default=domain)
        template = _ask("Template", default=template)
        network_name = _ask("Port group / network", default=network_name)
        ipv4_network = _ask_int("IPv4 prefix length", default=ipv4_network)
        ipv4_gateway = _ask("IPv4 gateway", default=ipv4_gateway)
        dns_servers = _ask_csv("DNS servers", default=dns_servers)
        dns_suffixes = _ask_csv("DNS suffixes", default=[domain])
        cpu = _ask_int("CPU", default=cpu)
        ram_mb = _ask_int("RAM MB", default=ram_mb)
        root_disk_gb = _ask_int("Root disk GB", default=root_disk_gb)

    return {
        "name": name,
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


def _ask(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    while True:
        value = input(f"{prompt}{suffix}: ").strip()
        if value:
            return value
        if default is not None:
            return default


def _ask_int(prompt: str, default: int | None = None) -> int:
    while True:
        value = _ask(prompt, str(default) if default is not None else None)
        try:
            return int(value)
        except ValueError:
            print("Enter a valid integer.")


def _ask_bool(prompt: str, default: bool = False) -> bool:
    default_label = "y" if default else "n"
    while True:
        value = input(f"{prompt} [y/n] [{default_label}]: ").strip().lower()
        if not value:
            return default
        if value in {"y", "yes"}:
            return True
        if value in {"n", "no"}:
            return False
        print("Enter y or n.")


def _ask_choice(prompt: str, choices: list[str], default: str | None = None) -> str:
    allowed = "/".join(choices)
    while True:
        value = _ask(f"{prompt} ({allowed})", default=default)
        if value in choices:
            return value
        print(f"Choose one of: {', '.join(choices)}")


def _ask_csv(prompt: str, default: list[str] | None = None) -> list[str]:
    default_text = ",".join(default) if default else None
    value = _ask(prompt, default=default_text)
    return [item.strip() for item in value.split(",") if item.strip()]


def _expand_ip_range(start_ip: str, count: int) -> list[str]:
    current = IPv4Address(start_ip)
    return [str(current + index) for index in range(count)]


def _resolve_defaults(environment_defaults: dict | None) -> tuple[dict, dict, dict]:
    request_defaults = dict(DEFAULT_REQUEST_DEFAULTS)
    vm_defaults = dict(DEFAULT_VM_DEFAULTS)
    ansible_defaults = dict(DEFAULT_ANSIBLE_DEFAULTS)

    if not environment_defaults:
        return request_defaults, vm_defaults, ansible_defaults

    request_defaults.update(environment_defaults.get("request", {}))
    vm_defaults.update(environment_defaults.get("vm", {}))
    ansible_defaults.update(environment_defaults.get("ansible", {}))
    return request_defaults, vm_defaults, ansible_defaults


def _print_active_defaults(request_defaults: dict, vm_defaults: dict, ansible_defaults: dict) -> None:
    print("Using defaults:")
    print(
        f"  Placement: {request_defaults['datacenter']} / {request_defaults['cluster']} / "
        f"{request_defaults['datastore']} / {request_defaults['vm_folder']}"
    )
    print(
        f"  VM: template={vm_defaults['template']}, network={vm_defaults['network']}, "
        f"gateway={vm_defaults['ipv4_gateway']}, cpu={vm_defaults['cpu']}, "
        f"ram={vm_defaults['ram_mb']}MB, disk={vm_defaults['root_disk_gb']}GB"
    )
    print(
        f"  DNS: domain={vm_defaults['domain']}, servers={', '.join(vm_defaults['dns_servers'])}"
    )
    print(
        f"  Ansible: project={ansible_defaults['project_path']}, ref={ansible_defaults['ref']}, "
        f"playbook={ansible_defaults['playbook']}"
    )
    print("")
