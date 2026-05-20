from __future__ import annotations

import argparse
import json
import os
import time
from copy import deepcopy
from pathlib import Path

from .api import ApiError, api_request
from .config import DEFAULT_OUTPUT_DIR, resolve_base_url
from .request_builder import default_request_id
from .wizard import (
    DEFAULT_ANSIBLE_DEFAULTS,
    DEFAULT_REQUEST_DEFAULTS,
    DEFAULT_VM_DEFAULTS,
    build_multiple_request_interactively,
    build_request_interactively,
)

KNOWN_ANSIBLE_PLAYBOOKS = [
    "playbooks/bootstrap_linux.yml",
    "playbooks/site.yml",
]

HELP_TOPICS = {
    "overview": """Moregard quick guide

Main flows:
  moregard show
    Show known VMs.

  moregard create
    Interactive VM creation wizard.

  moregard delete vm-example-01
    Create a safe deletion plan for one VM.

  moregard update vm-example-01
    Interactive VM update wizard.

  moregard ansible-run vm-example-01
    Run Ansible directly and choose a playbook interactively.

  moregard apply REQ-...
    Apply a previously created request.

Useful help topics:
  moregard help create
  moregard help delete
  moregard help multiply
  moregard help update
  moregard help ansible
  moregard help requests
""",
    "create": """Create a VM request

Interactive mode:
  moregard create
  moregard create vm-example-01

Preview without launching a pipeline:
  moregard preview

Create from JSON file:
  moregard create --request-file examples/tf-test-01.json

Create and wait for pipeline:
  moregard create --wait

By default Moregard preserves already managed VMs in the request so that a
single new machine does not look like a full environment replacement.
Use --replace-all only when you intentionally want to send the full desired set.
""",
    "delete": """Delete one managed VM safely

Create a deletion plan:
  moregard delete vm-example-01

Create a deletion plan and wait for the pipeline:
  moregard delete vm-example-01 --wait

Skip the interactive confirmation:
  moregard delete vm-example-01 --yes

Moregard preserves every other live VM automatically and only allows the plan
to proceed when Terraform wants to delete exactly the VM you named.
""",
    "multiply": """Create several similar VMs in one request

Interactive mode:
  moregard multiply

Typical flow:
  - choose how many VMs to create
  - choose a prefix like vm-example-
  - choose a starting number like 2
  - choose a starting IP like 192.0.2.20
  - Moregard generates names and IPs automatically
""",
    "update": """Update an existing VM

Interactive mode:
  moregard update vm-example-01

Change only RAM:
  moregard update vm-example-01 --ram-mb 4096

Change CPU and VLAN:
  moregard update vm-example-01 --cpu 4 --network VLAN200

Add Ansible during update:
  moregard update vm-example-01 --playbook playbooks/site.yml --service-profile nginx
""",
    "ansible": """Run Ansible without Terraform

Interactive playbook selection:
  moregard ansible-run vm-example-01

Run bootstrap explicitly:
  moregard ansible-run vm-example-01 --playbook playbooks/bootstrap_linux.yml

Run site playbook with nginx:
  moregard ansible-run vm-example-01 --playbook playbooks/site.yml --service-profile nginx

Run site playbook with ftp:
  moregard ansible-run vm-example-01 --playbook playbooks/site.yml --service-profile ftp
""",
    "requests": """Work with saved requests

Show known VMs:
  moregard show

Show one VM config:
  moregard show config vm-example-01

Show saved requests:
  moregard show requests

Show one request:
  moregard show request REQ-EXAMPLE-001

Check or wait for pipeline:
  moregard pipeline REQ-EXAMPLE-001
  moregard pipeline REQ-EXAMPLE-001 --wait

Apply request:
  moregard apply REQ-EXAMPLE-001 --requested-by operator --wait
""",
}


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()

    if not hasattr(args, "func"):
        parser.print_help()
        return 1

    try:
        return args.func(args)
    except ApiError as exc:
        print(f"Error: {exc}")
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.")
        return 130


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vm-orchestrator-cli", description="CLI for the VM Orchestrator backend")
    subparsers = parser.add_subparsers(dest="command")

    health = subparsers.add_parser("health", help="Check backend health")
    _add_base_url_arg(health)
    health.set_defaults(func=cmd_health)

    help_cmd = subparsers.add_parser("help", help="Show a practical Moregard manual")
    help_cmd.add_argument("topic", nargs="?", default="overview", choices=sorted(HELP_TOPICS.keys()))
    help_cmd.set_defaults(func=cmd_help)

    show = subparsers.add_parser("show", help="Show known VMs and saved request data")
    show.add_argument(
        "--include-history",
        action="store_true",
        help="Include VMs that exist only in backend request history when live Terraform state is unavailable",
    )
    _add_base_url_arg(show)
    show_subparsers = show.add_subparsers(dest="show_command")
    show.set_defaults(func=cmd_show_vms)

    show_config = show_subparsers.add_parser("config", help="Show full saved config for one VM")
    show_config.add_argument("vm_name")
    show_config.add_argument("--json", action="store_true", help="Show raw JSON instead of formatted output")
    _add_base_url_arg(show_config)
    show_config.set_defaults(func=cmd_show_vm_config)

    show_requests = show_subparsers.add_parser("requests", help="Show saved requests")
    _add_base_url_arg(show_requests)
    show_requests.set_defaults(func=cmd_show_requests)

    show_request = show_subparsers.add_parser("request", help="Show one saved request")
    show_request.add_argument("request_id")
    _add_base_url_arg(show_request)
    show_request.set_defaults(func=cmd_show_request)

    preview = subparsers.add_parser("preview", help="Preview Terraform and pipeline payload")
    preview.add_argument("vm_name", nargs="?", help="Optional VM name shortcut for interactive preview")
    _add_base_url_arg(preview)
    _add_request_file_arg(preview)
    _add_output_file_arg(preview)
    _add_replace_all_arg(preview)
    preview.set_defaults(func=cmd_preview)

    create = subparsers.add_parser("create", help="Create request and start plan pipeline")
    create.add_argument("vm_name", nargs="?", help="Optional VM name shortcut for interactive creation")
    _add_base_url_arg(create)
    _add_request_file_arg(create)
    _add_output_file_arg(create)
    _add_replace_all_arg(create)
    _add_wait_args(create)
    create.set_defaults(func=cmd_create)

    delete = subparsers.add_parser("delete", help="Create a safe deletion plan for one managed VM")
    delete.add_argument("vm_name", help="VM name to delete")
    delete.add_argument("--requested-by", help="Operator name for the deletion request")
    delete.add_argument("--yes", action="store_true", help="Skip the interactive confirmation prompt")
    _add_base_url_arg(delete)
    _add_output_file_arg(delete)
    _add_wait_args(delete)
    delete.set_defaults(func=cmd_delete)

    multiply = subparsers.add_parser("multiply", help="Create one request for several similar VMs")
    _add_base_url_arg(multiply)
    _add_output_file_arg(multiply)
    _add_replace_all_arg(multiply)
    _add_wait_args(multiply)
    multiply.set_defaults(func=cmd_multiply)

    update = subparsers.add_parser("update", help="Create a new plan request by modifying an existing VM config")
    update.add_argument("vm_name", help="VM name to update")
    update.add_argument("--requested-by", help="Operator name for the update request")
    update.add_argument("--cpu", type=int, help="New CPU value")
    update.add_argument("--ram-mb", type=int, help="New RAM value in MB")
    update.add_argument("--root-disk-gb", type=int, help="New root disk size in GB")
    update.add_argument("--network", help="New VLAN / network name")
    update.add_argument("--ipv4-address", help="New IPv4 address")
    update.add_argument("--ipv4-gateway", help="New IPv4 gateway")
    update.add_argument("--playbook", help="Override Ansible playbook for the new request")
    update.add_argument(
        "--service-profile",
        action="append",
        default=None,
        help="Replace service profiles; may be repeated, for example --service-profile nginx",
    )
    _add_base_url_arg(update)
    _add_output_file_arg(update)
    _add_wait_args(update)
    update.set_defaults(func=cmd_update)

    status = subparsers.add_parser("status", help="Get saved request status")
    status.add_argument("request_id")
    status.add_argument("--json", action="store_true", help="Show raw JSON instead of formatted output")
    _add_base_url_arg(status)
    status.set_defaults(func=cmd_status)

    pipeline = subparsers.add_parser("pipeline", help="Get live pipeline status from backend")
    pipeline.add_argument("request_id")
    pipeline.add_argument("--json", action="store_true", help="Show raw JSON instead of formatted output")
    _add_base_url_arg(pipeline)
    _add_wait_args(pipeline)
    pipeline.set_defaults(func=cmd_pipeline)

    apply_cmd = subparsers.add_parser("apply", help="Start apply pipeline for an existing request")
    apply_cmd.add_argument("request_id")
    apply_cmd.add_argument("--requested-by", required=True, help="Operator name for the apply action")
    _add_base_url_arg(apply_cmd)
    _add_wait_args(apply_cmd)
    apply_cmd.set_defaults(func=cmd_apply)

    ansible_run = subparsers.add_parser("ansible-run", help="Run an Ansible playbook directly without Terraform")
    ansible_run.add_argument("target", help="Target host name, for example vm-example-01")
    ansible_run.add_argument("--playbook", help="Playbook path, for example playbooks/site.yml")
    ansible_run.add_argument("--requested-by", help="Operator name for the Ansible run")
    ansible_run.add_argument("--limit", help="Optional Ansible limit override")
    ansible_run.add_argument("--project-path", help="Optional Ansible GitLab project path override")
    ansible_run.add_argument("--ref", help="Optional Ansible branch or tag override")
    ansible_run.add_argument(
        "--service-profile",
        action="append",
        default=[],
        help="Service profile to enable; may be repeated, for example --service-profile nginx",
    )
    _add_base_url_arg(ansible_run)
    ansible_run.set_defaults(func=cmd_ansible_run)

    return parser


def _add_base_url_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--base-url", help="Backend API base URL, for example http://127.0.0.1:8000")


def _add_request_file_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--request-file", type=Path, help="Load request JSON from file instead of interactive mode")


def _add_output_file_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--output-file", type=Path, help="Write the generated request JSON to a file")


def _add_wait_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--wait", action="store_true", help="Wait for pipeline completion after the request")
    parser.add_argument("--interval", type=int, default=10, help="Polling interval in seconds while waiting")
    parser.add_argument("--max-polls", type=int, default=180, help="Maximum polling attempts while waiting")


def _add_replace_all_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--replace-all",
        action="store_true",
        help="Send exactly the VMs from this request and do not preserve already managed machines",
    )


def _load_request(args: argparse.Namespace) -> dict:
    if args.request_file:
        return json.loads(args.request_file.read_text(encoding="utf-8"))
    base_url = resolve_base_url(getattr(args, "base_url", None))
    return build_request_interactively(
        getattr(args, "vm_name", None),
        environment_defaults=_load_environment_defaults(base_url),
    )


def _maybe_write_request(args: argparse.Namespace, payload: dict) -> None:
    output_path = args.output_file
    if output_path is None and not getattr(args, "request_file", None):
        output_dir = Path(DEFAULT_OUTPUT_DIR)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{payload['request_id']}.json"

    if output_path:
        output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Saved request JSON to {output_path}")


def _print_json(body: dict) -> None:
    print(json.dumps(body, indent=2, ensure_ascii=False))


def _print_rows(headers: list[str], rows: list[list[object]]) -> None:
    string_rows = [[str(cell) for cell in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in string_rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    header_line = "  ".join(header.ljust(widths[index]) for index, header in enumerate(headers))
    separator = "  ".join("-" * widths[index] for index in range(len(headers)))
    print(header_line)
    print(separator)
    for row in string_rows:
        print("  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row)))


def _watch_pipeline(base_url: str, request_id: str, interval: int, max_polls: int) -> int:
    final_request_states = {"planned", "applied", "configured", "failed"}
    final_pipeline_states = {"success", "failed", "canceled"}

    for attempt in range(1, max_polls + 1):
        response = api_request(base_url, "GET", f"/api/v1/provisioning/requests/{request_id}/pipeline")
        body = response.body
        pipeline_status = body.get("pipeline_status")
        request_status = body.get("request_status")

        status_line = (
            f"[{attempt}/{max_polls}] "
            f"pipeline_status={pipeline_status} "
            f"request_status={request_status}"
        )
        plan_summary = body.get("plan_summary") or {}
        if any(plan_summary.values()):
            status_line += (
                f" plan=create:{plan_summary.get('create', 0)}"
                f"/change:{plan_summary.get('change', 0)}"
                f"/destroy:{plan_summary.get('destroy', 0)}"
            )
        print(status_line)

        if request_status in final_request_states or pipeline_status in final_pipeline_states:
            _print_pipeline_summary(body)
            return 0 if request_status != "failed" and pipeline_status != "failed" else 1

        time.sleep(interval)

    print("Timed out while waiting for final pipeline state.")
    return 1


def cmd_health(args: argparse.Namespace) -> int:
    response = api_request(resolve_base_url(args.base_url), "GET", "/health")
    if isinstance(response.body, dict) and "checks" in response.body:
        _print_health_summary(response.body)
    else:
        _print_json(response.body)
    return 0


def cmd_help(args: argparse.Namespace) -> int:
    print(HELP_TOPICS[args.topic])
    return 0


def cmd_show_vms(args: argparse.Namespace) -> int:
    response = api_request(resolve_base_url(args.base_url), "GET", "/api/v1/vms")
    vms = response.body
    history_only = [vm for vm in vms if vm.get("state_source") != "terraform_state"]

    if not args.include_history:
        vms = [vm for vm in vms if vm.get("state_source") == "terraform_state"]

    if not vms:
        if history_only and not args.include_history:
            print("No live VMs confirmed from Terraform state.")
            print("Use `moregard show --include-history` to inspect request-history entries.")
        else:
            print("No known VMs.")
        return 0

    rows = [
        [
            vm.get("name", ""),
            vm.get("ipv4_address", ""),
            vm.get("network", ""),
            vm.get("ram_mb", ""),
            vm.get("cpu", ""),
            vm.get("state_source", ""),
        ]
        for vm in vms
    ]
    _print_rows(["NAME", "IP", "VLAN", "RAM_MB", "CPU", "SOURCE"], rows)
    if history_only and not args.include_history:
        print("")
        print(f"Hidden {len(history_only)} request-history-only entries. Use `moregard show --include-history` to see them.")
    return 0


def cmd_show_vm_config(args: argparse.Namespace) -> int:
    response = api_request(resolve_base_url(args.base_url), "GET", f"/api/v1/vms/{args.vm_name}")
    if args.json:
        _print_json(response.body)
    else:
        _print_vm_config(response.body)
    return 0


def cmd_show_requests(args: argparse.Namespace) -> int:
    response = api_request(resolve_base_url(args.base_url), "GET", "/api/v1/provisioning/requests")
    requests = response.body
    if not requests:
        print("No saved requests in backend database.")
        return 0

    rows = [
        [
            item.get("request_id", ""),
            item.get("operation", ""),
            item.get("status", ""),
            item.get("requested_by", ""),
            item.get("updated_at", ""),
        ]
        for item in requests
    ]
    _print_rows(["REQUEST_ID", "OPERATION", "STATUS", "REQUESTED_BY", "UPDATED_AT"], rows)
    return 0


def cmd_show_request(args: argparse.Namespace) -> int:
    response = api_request(resolve_base_url(args.base_url), "GET", f"/api/v1/provisioning/requests/{args.request_id}")
    _print_json(response.body)
    return 0


def _print_vm_config(body: dict) -> None:
    vm = body.get("vm", {})
    hardware = vm.get("hardware", {})
    network = vm.get("network", {})
    placement = _effective_placement(vm.get("placement", {}), body.get("defaults", {}))

    sections: list[tuple[str, list[tuple[str, object]]]] = [
        (
            "Summary",
            [
                ("Name", body.get("name")),
                ("State source", body.get("state_source", "request_history")),
            ],
        ),
        (
            "Placement",
            [
                ("Datacenter", placement.get("datacenter")),
                ("Cluster", placement.get("cluster")),
                ("Datastore", placement.get("datastore")),
                ("VM folder", placement.get("vm_folder")),
                ("Template", vm.get("template")),
                ("Computer name", vm.get("computer_name") or vm.get("name")),
            ],
        ),
        (
            "Hardware",
            [
                ("CPU", hardware.get("cpu")),
                ("RAM (MB)", hardware.get("ram_mb")),
                ("Root disk (GB)", hardware.get("root_disk_gb")),
                ("Firmware", hardware.get("firmware")),
                ("Thin provisioned", _format_bool(hardware.get("thin_provisioned"))),
                ("EFI secure boot", _format_bool(hardware.get("efi_secure_boot_enabled"))),
            ],
        ),
        (
            "Network",
            [
                ("VLAN", network.get("network")),
                ("IPv4 address", network.get("ipv4_address")),
                ("IPv4 network", network.get("ipv4_network")),
                ("Gateway", network.get("ipv4_gateway")),
                ("Domain", network.get("domain")),
                ("DNS servers", ", ".join(network.get("dns_server_list") or []) or "-"),
                ("DNS suffixes", ", ".join(network.get("dns_suffix_list") or []) or "-"),
            ],
        ),
    ]

    for index, (title, rows) in enumerate(sections):
        if index:
            print()
        print(title)
        print("-" * len(title))
        width = max(len(label) for label, _ in rows)
        for label, value in rows:
            print(f"{label.ljust(width)} : {_display(value)}")


def _effective_placement(placement: dict, defaults: dict) -> dict:
    return {
        "datacenter": placement.get("datacenter") or defaults.get("datacenter"),
        "cluster": placement.get("cluster") or defaults.get("cluster"),
        "datastore": placement.get("datastore") or defaults.get("datastore"),
        "vm_folder": placement.get("vm_folder") or defaults.get("vm_folder"),
    }


def _display(value: object) -> str:
    if value in (None, "", []):
        return "-"
    return str(value)


def _format_bool(value: object) -> str:
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return "-"


def cmd_preview(args: argparse.Namespace) -> int:
    base_url = resolve_base_url(args.base_url)
    original_payload = _load_request(args)
    payload = _merge_existing_vms(base_url, original_payload, replace_all=args.replace_all)
    _maybe_write_request(args, payload)
    response = api_request(base_url, "POST", "/api/v1/provisioning/payload", payload)
    _print_preview_summary(payload, response.body, original_vm_count=len(original_payload.get("vms", [])))
    return 0


def cmd_create(args: argparse.Namespace) -> int:
    base_url = resolve_base_url(args.base_url)
    original_payload = _load_request(args)
    payload = _merge_existing_vms(base_url, original_payload, replace_all=args.replace_all)
    _maybe_write_request(args, payload)
    response = api_request(base_url, "POST", "/api/v1/provisioning/requests", payload)
    _print_request_result_summary(payload, response.body, original_vm_count=len(original_payload.get("vms", [])))
    if args.wait:
        return _watch_pipeline(base_url, response.body["request_id"], args.interval, args.max_polls)
    return 0


def cmd_multiply(args: argparse.Namespace) -> int:
    base_url = resolve_base_url(args.base_url)
    original_payload = build_multiple_request_interactively(environment_defaults=_load_environment_defaults(base_url))
    payload = _merge_existing_vms(
        base_url,
        original_payload,
        replace_all=args.replace_all,
    )
    _maybe_write_request(args, payload)
    response = api_request(base_url, "POST", "/api/v1/provisioning/requests", payload)
    _print_request_result_summary(payload, response.body, original_vm_count=len(original_payload.get("vms", [])))
    if args.wait:
        return _watch_pipeline(base_url, response.body["request_id"], args.interval, args.max_polls)
    return 0


def cmd_delete(args: argparse.Namespace) -> int:
    base_url = resolve_base_url(args.base_url)
    summaries = [
        vm for vm in api_request(base_url, "GET", "/api/v1/vms").body
        if vm.get("state_source") == "terraform_state"
    ]
    if not summaries:
        raise ApiError("No live VMs are currently visible from Terraform state, so safe delete cannot build a trusted request.")

    target_detail = api_request(base_url, "GET", f"/api/v1/vms/{args.vm_name}").body
    environment_defaults = _load_environment_defaults(base_url) or {}
    request_defaults = deepcopy(DEFAULT_REQUEST_DEFAULTS)
    request_defaults.update(target_detail.get("defaults", {}))
    request_defaults.update(environment_defaults.get("request", {}))

    remaining_vms: list[dict] = []
    preserved_names: list[str] = []
    for summary in summaries:
        vm_name = summary.get("name")
        if not vm_name or vm_name == args.vm_name:
            continue

        detail = api_request(base_url, "GET", f"/api/v1/vms/{vm_name}").body
        preserved_vm = deepcopy(detail.get("vm", {}))
        preserved_vm["placement"] = _effective_placement(
            preserved_vm.get("placement", {}),
            detail.get("defaults", {}),
        )
        remaining_vms.append(preserved_vm)
        preserved_names.append(vm_name)

    payload = {
        "request_id": default_request_id(),
        "requested_by": args.requested_by or os.getenv("USER") or os.getenv("LOGNAME") or "unknown",
        "operation": "plan",
        "defaults": request_defaults,
        "vms": remaining_vms,
        "ansible": {"enabled": False},
        "allow_destroy_vm_names": [args.vm_name],
    }

    if not args.yes and os.isatty(0) and not _confirm_delete(args.vm_name, preserved_names):
        print("Cancelled.")
        return 130

    _maybe_write_request(args, payload)
    response = api_request(base_url, "POST", "/api/v1/provisioning/requests", payload)
    _print_delete_result_summary(payload, response.body, preserved_names=preserved_names)
    if args.wait:
        return _watch_pipeline(base_url, response.body["request_id"], args.interval, args.max_polls)
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    base_url = resolve_base_url(args.base_url)
    vm_detail = api_request(base_url, "GET", f"/api/v1/vms/{args.vm_name}").body
    source_request_id = vm_detail["request_id"]
    source_request = api_request(base_url, "GET", f"/api/v1/provisioning/requests/{source_request_id}").body
    payload = deepcopy(source_request["request_payload"])

    payload["request_id"] = default_request_id()
    payload["requested_by"] = args.requested_by or os.getenv("USER") or os.getenv("LOGNAME") or "unknown"
    payload["operation"] = "plan"
    # Update requests must always start from a clean destroy allow-list.
    # Otherwise a VM that was preserved inside a prior delete request can
    # inherit that explicit destroy permission into an unrelated update.
    payload["allow_destroy_vm_names"] = []

    target_vm = None
    for vm in payload.get("vms", []):
        if vm.get("name") == args.vm_name:
            target_vm = vm
            break

    if target_vm is None:
        raise ApiError(f"VM '{args.vm_name}' was not found inside saved request '{source_request_id}'.")

    hardware = target_vm.setdefault("hardware", {})
    network = target_vm.setdefault("network", {})
    ansible = payload.setdefault("ansible", {})

    if _update_args_are_empty(args):
        _collect_update_inputs(args, vm_detail, hardware, network, ansible)

    # A plain infrastructure update should not automatically trigger downstream
    # Ansible unless the operator explicitly asks for it via playbook or service profiles.
    ansible["enabled"] = False

    if args.cpu is not None:
        hardware["cpu"] = args.cpu
    if args.ram_mb is not None:
        hardware["ram_mb"] = args.ram_mb
    if args.root_disk_gb is not None:
        hardware["root_disk_gb"] = args.root_disk_gb
    if args.network:
        network["network"] = args.network
    if args.ipv4_address:
        network["ipv4_address"] = args.ipv4_address
    if args.ipv4_gateway:
        network["ipv4_gateway"] = args.ipv4_gateway
    if args.playbook:
        ansible["enabled"] = True
        ansible["playbook"] = args.playbook
    if args.service_profile is not None:
        ansible["enabled"] = True
        ansible["service_profiles"] = args.service_profile

    _maybe_write_request(args, payload)
    response = api_request(base_url, "POST", "/api/v1/provisioning/requests", payload)
    _print_request_result_summary(payload, response.body, original_vm_count=len(payload.get("vms", [])))
    if args.wait:
        return _watch_pipeline(base_url, response.body["request_id"], args.interval, args.max_polls)
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    response = api_request(resolve_base_url(args.base_url), "GET", f"/api/v1/provisioning/requests/{args.request_id}")
    if args.json:
        _print_json(response.body)
    else:
        _print_status_summary(response.body)
    return 0


def _update_args_are_empty(args: argparse.Namespace) -> bool:
    return all(
        value is None
        for value in (
            args.cpu,
            args.ram_mb,
            args.root_disk_gb,
            args.network,
            args.ipv4_address,
            args.ipv4_gateway,
            args.playbook,
            args.service_profile,
        )
    )


def _collect_update_inputs(
    args: argparse.Namespace,
    vm_detail: dict,
    hardware: dict,
    network: dict,
    ansible: dict,
) -> None:
    if not os.isatty(0):
        return

    print(f"Updating VM: {vm_detail['name']}")
    print(f"State source: {vm_detail.get('state_source', 'request_history')}")
    print("Press Enter to keep the current value.\n")

    args.cpu = _prompt_int("CPU", hardware.get("cpu"))
    args.ram_mb = _prompt_int("RAM (MB)", hardware.get("ram_mb"))
    args.root_disk_gb = _prompt_int("Root disk (GB)", hardware.get("root_disk_gb"))
    args.network = _prompt_text("Network / VLAN", network.get("network"))
    args.ipv4_address = _prompt_text("IPv4 address", network.get("ipv4_address"))
    args.ipv4_gateway = _prompt_text("IPv4 gateway", network.get("ipv4_gateway"))

    if _prompt_yes_no("Run Ansible as part of this update?", default=False):
        saved_playbook = ansible.get("playbook")
        args.playbook = _select_ansible_playbook(saved_playbook)
        profiles = _prompt_text(
            "Service profiles (comma-separated, blank for none)",
            ",".join(ansible.get("service_profiles", [])),
        )
        args.service_profile = [item.strip() for item in profiles.split(",") if item.strip()] if profiles else []


def _prompt_text(label: str, current: str | None) -> str | None:
    suffix = f" [{current}]" if current not in (None, "") else ""
    raw = input(f"{label}{suffix}: ").strip()
    return raw or None


def _prompt_int(label: str, current: int | None) -> int | None:
    while True:
        raw = _prompt_text(label, str(current) if current is not None else None)
        if raw is None:
            return None
        if raw.isdigit():
            return int(raw)
        print("Please enter a whole number or press Enter to keep the current value.")


def _prompt_yes_no(label: str, *, default: bool) -> bool:
    suffix = " [y/N]" if not default else " [Y/n]"
    raw = input(f"{label}{suffix}: ").strip().lower()
    if not raw:
        return default
    return raw in {"y", "yes"}


def cmd_pipeline(args: argparse.Namespace) -> int:
    response = api_request(resolve_base_url(args.base_url), "GET", f"/api/v1/provisioning/requests/{args.request_id}/pipeline")
    if args.json:
        _print_json(response.body)
    else:
        _print_pipeline_summary(response.body)
    if args.wait:
        return _watch_pipeline(resolve_base_url(args.base_url), args.request_id, args.interval, args.max_polls)
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    base_url = resolve_base_url(args.base_url)
    payload = {"requested_by": args.requested_by}
    response = api_request(base_url, "POST", f"/api/v1/provisioning/requests/{args.request_id}/apply", payload)
    _print_apply_result_summary(response.body, requested_by=args.requested_by)
    if args.wait:
        return _watch_pipeline(base_url, response.body["request_id"], args.interval, args.max_polls)
    return 0


def cmd_ansible_run(args: argparse.Namespace) -> int:
    base_url = resolve_base_url(args.base_url)
    vm_detail = api_request(base_url, "GET", f"/api/v1/vms/{args.target}").body
    saved_playbook = vm_detail.get("ansible", {}).get("playbook")
    playbook = args.playbook or _select_ansible_playbook(saved_playbook)
    requested_by = args.requested_by or os.getenv("USER") or os.getenv("LOGNAME") or "unknown"

    payload = {
        "requested_by": requested_by,
        "target": args.target,
        "playbook": playbook,
        "project_path": args.project_path,
        "ref": args.ref,
        "limit": args.limit,
        "service_profiles": args.service_profile,
    }
    response = api_request(base_url, "POST", "/api/v1/ansible/runs", payload)
    _print_ansible_run_summary(response.body)
    return 0


def _select_ansible_playbook(saved_playbook: str | None) -> str:
    choices: list[str] = []
    if saved_playbook:
        choices.append(saved_playbook)
    for playbook in KNOWN_ANSIBLE_PLAYBOOKS:
        if playbook not in choices:
            choices.append(playbook)

    if not os.isatty(0):
        return choices[0]

    print("Select Ansible playbook:")
    for index, playbook in enumerate(choices, start=1):
        suffix = " (saved default)" if playbook == saved_playbook else ""
        print(f"  {index}. {playbook}{suffix}")
    print(f"  {len(choices) + 1}. custom path")

    while True:
        raw = input(f"Choice [1-{len(choices) + 1}]: ").strip()
        if not raw:
            return choices[0]
        if raw.isdigit():
            selected = int(raw)
            if 1 <= selected <= len(choices):
                return choices[selected - 1]
            if selected == len(choices) + 1:
                custom = input("Playbook path: ").strip()
                if custom:
                    return custom
        print("Please choose one of the listed options.")


def _merge_existing_vms(base_url: str, payload: dict, *, replace_all: bool) -> dict:
    if replace_all:
        return payload

    incoming_vms = payload.get("vms", [])
    incoming_names = {
        vm.get("name")
        for vm in incoming_vms
        if isinstance(vm, dict) and vm.get("name")
    }

    summaries = api_request(base_url, "GET", "/api/v1/vms").body
    preserved_vms: list[dict] = []

    for summary in summaries:
        vm_name = summary.get("name")
        if not vm_name or vm_name in incoming_names:
            continue

        detail = api_request(base_url, "GET", f"/api/v1/vms/{vm_name}").body
        preserved_vm = deepcopy(detail.get("vm", {}))
        preserved_vm["placement"] = _effective_placement(
            preserved_vm.get("placement", {}),
            detail.get("defaults", {}),
        )
        preserved_vms.append(preserved_vm)

    if not preserved_vms:
        return payload

    merged_payload = deepcopy(payload)
    merged_payload["vms"] = preserved_vms + incoming_vms

    print(
        "Preserving already managed VMs in this request to avoid accidental deletions: "
        f"{len(preserved_vms)} VM(s)."
    )
    print("Use --replace-all only when you intentionally want the request to redefine the full environment.")
    return merged_payload


def _load_environment_defaults(base_url: str) -> dict | None:
    try:
        summaries = api_request(base_url, "GET", "/api/v1/vms").body
    except ApiError:
        return None

    if not summaries:
        return None

    reference_name = summaries[0].get("name")
    if not reference_name:
        return None

    try:
        detail = api_request(base_url, "GET", f"/api/v1/vms/{reference_name}").body
    except ApiError:
        return None

    vm = detail.get("vm", {})
    hardware = vm.get("hardware", {})
    network = vm.get("network", {})
    placement = _effective_placement(vm.get("placement", {}), detail.get("defaults", {}))
    ansible = detail.get("ansible", {})
    domain = network.get("domain") or ((network.get("dns_suffix_list") or [None])[0])

    return {
        "request": {
            "datacenter": placement.get("datacenter") or DEFAULT_REQUEST_DEFAULTS["datacenter"],
            "cluster": placement.get("cluster") or DEFAULT_REQUEST_DEFAULTS["cluster"],
            "datastore": placement.get("datastore") or DEFAULT_REQUEST_DEFAULTS["datastore"],
            "vm_folder": placement.get("vm_folder") or DEFAULT_REQUEST_DEFAULTS["vm_folder"],
            "allow_unverified_ssl": detail.get("defaults", {}).get("allow_unverified_ssl", True),
        },
        "vm": {
            "template": vm.get("template") or DEFAULT_VM_DEFAULTS["template"],
            "domain": domain or DEFAULT_VM_DEFAULTS["domain"],
            "network": network.get("network") or DEFAULT_VM_DEFAULTS["network"],
            "ipv4_network": network.get("ipv4_network") or DEFAULT_VM_DEFAULTS["ipv4_network"],
            "ipv4_gateway": network.get("ipv4_gateway") or DEFAULT_VM_DEFAULTS["ipv4_gateway"],
            "dns_servers": network.get("dns_server_list") or DEFAULT_VM_DEFAULTS["dns_servers"],
            "cpu": hardware.get("cpu") or DEFAULT_VM_DEFAULTS["cpu"],
            "ram_mb": hardware.get("ram_mb") or DEFAULT_VM_DEFAULTS["ram_mb"],
            "root_disk_gb": hardware.get("root_disk_gb") or DEFAULT_VM_DEFAULTS["root_disk_gb"],
        },
        "ansible": {
            "project_path": ansible.get("project_path") or DEFAULT_ANSIBLE_DEFAULTS["project_path"],
            "ref": ansible.get("ref") or DEFAULT_ANSIBLE_DEFAULTS["ref"],
            "playbook": ansible.get("playbook") or DEFAULT_ANSIBLE_DEFAULTS["playbook"],
        },
    }


def _print_preview_summary(payload: dict, response_body: dict, *, original_vm_count: int) -> None:
    print("Preview")
    print("-------")
    print(f"Request ID      : {payload.get('request_id')}")
    print(f"Operation       : {payload.get('operation')}")
    print(f"VMs in request  : {len(payload.get('vms', []))}")
    print(f"New VMs         : {original_vm_count}")
    print(f"Preserved VMs   : {max(len(payload.get('vms', [])) - original_vm_count, 0)}")
    print(f"Ansible enabled : {_format_bool(payload.get('ansible', {}).get('enabled'))}")
    print("")
    print("Preview only. No pipeline was started.")


def _print_request_result_summary(payload: dict, response_body: dict, *, original_vm_count: int) -> None:
    vm_names = [vm.get("name", "?") for vm in payload.get("vms", [])]
    ansible = payload.get("ansible", {})
    service_profiles = ansible.get("service_profiles") or []

    print("Request Created")
    print("---------------")
    print(f"Request ID      : {response_body.get('request_id')}")
    print(f"Operation       : {payload.get('operation')}")
    print(f"Status          : {response_body.get('status')}")
    print(f"VMs in request  : {len(vm_names)}")
    print(f"New VMs         : {original_vm_count}")
    print(f"Preserved VMs   : {max(len(vm_names) - original_vm_count, 0)}")
    print(f"VM names        : {', '.join(vm_names[:6])}{_overflow_suffix(vm_names, 6)}")
    print(f"Ansible enabled : {_format_bool(ansible.get('enabled'))}")
    if ansible.get("enabled"):
        print(f"Playbook        : {ansible.get('playbook') or '-'}")
        print(f"Profiles        : {', '.join(service_profiles) if service_profiles else '-'}")
    print(f"Pipeline ID     : {response_body.get('pipeline_id') or '-'}")
    print(f"Pipeline URL    : {response_body.get('pipeline_web_url') or '-'}")
    print("")
    print(f"Next: moregard pipeline {response_body.get('request_id')} --wait")
    if payload.get("operation") == "plan":
        print(
            f"Then: moregard apply {response_body.get('request_id')} "
            f"--requested-by {payload.get('requested_by')}"
        )


def _confirm_delete(vm_name: str, preserved_names: list[str]) -> bool:
    print("Delete Plan")
    print("-----------")
    print(f"VM to delete     : {vm_name}")
    print("")
    print("This creates a Terraform plan that is allowed to delete only the VM above.")
    return _prompt_yes_no("Create deletion plan?", default=False)


def _print_delete_result_summary(payload: dict, response_body: dict, *, preserved_names: list[str]) -> None:
    delete_names = payload.get("allow_destroy_vm_names") or []
    print("Deletion Plan Created")
    print("---------------------")
    print(f"Request ID      : {response_body.get('request_id')}")
    print(f"Operation       : {payload.get('operation')}")
    print(f"Status          : {response_body.get('status')}")
    print(f"Delete VMs      : {', '.join(delete_names) if delete_names else '-'}")
    print(f"Pipeline ID     : {response_body.get('pipeline_id') or '-'}")
    print(f"Pipeline URL    : {response_body.get('pipeline_web_url') or '-'}")
    print("")
    print("Next: review the plan result, then apply it only if the delete target is correct.")
    print(f"Next: moregard pipeline {response_body.get('request_id')} --wait")
    print(
        f"Then: moregard apply {response_body.get('request_id')} "
        f"--requested-by {payload.get('requested_by')}"
    )


def _print_apply_result_summary(response_body: dict, *, requested_by: str) -> None:
    print("Apply Triggered")
    print("---------------")
    print(f"Request ID      : {response_body.get('request_id')}")
    print(f"Requested by    : {requested_by}")
    print(f"Status          : {response_body.get('status')}")
    print(f"Pipeline ID     : {response_body.get('pipeline_id') or '-'}")
    print(f"Pipeline URL    : {response_body.get('pipeline_web_url') or '-'}")
    print("")
    print(f"Next: moregard pipeline {response_body.get('request_id')} --wait")


def _print_ansible_run_summary(response_body: dict) -> None:
    profiles = response_body.get("service_profiles") or []
    print("Ansible Run Started")
    print("-------------------")
    print(f"Target          : {response_body.get('target')}")
    print(f"Requested by    : {response_body.get('requested_by')}")
    print(f"Playbook        : {response_body.get('playbook')}")
    print(f"Limit           : {response_body.get('limit')}")
    print(f"Profiles        : {', '.join(profiles) if profiles else '-'}")
    print(f"Pipeline ID     : {response_body.get('pipeline_id') or '-'}")
    print(f"Pipeline URL    : {response_body.get('pipeline_web_url') or '-'}")


def _overflow_suffix(items: list[str], shown: int) -> str:
    hidden = len(items) - shown
    if hidden <= 0:
        return ""
    return f", and {hidden} more"


def _print_health_summary(body: dict) -> None:
    checks = body.get("checks", {})
    print("Health")
    print("------")
    print(f"Overall status         : {body.get('status', '-')}")
    print(f"Environment            : {body.get('environment', '-')}")

    backend = checks.get("backend_api", {})
    print(f"Backend API            : {_health_label(backend)}")

    terraform_state = checks.get("terraform_state_access", {})
    print(f"Terraform state access : {_health_label(terraform_state)}")

    live_vms = checks.get("live_vms_visible", {})
    live_label = _health_label(live_vms)
    count = live_vms.get("count")
    if count is not None:
        live_label = f"{live_label} ({count})"
    print(f"Live VMs visible       : {live_label}")

    gitlab_api = checks.get("gitlab_api", {})
    print(f"GitLab API             : {_health_label(gitlab_api)}")

    ansible_trigger = checks.get("ansible_project_trigger", {})
    print(f"Ansible project        : {_health_label(ansible_trigger)}")


def _health_label(check: dict) -> str:
    status = check.get("status", "unknown")
    message = check.get("message")
    if status == "ok":
        return "OK"
    if status == "skipped":
        return f"SKIPPED - {message}" if message else "SKIPPED"
    return f"ERROR - {message}" if message else "ERROR"


def _print_status_summary(body: dict) -> None:
    payload = body.get("request_payload", {})
    vms = payload.get("vms", [])
    vm_names = [vm.get("name", "?") for vm in vms]
    ansible = payload.get("ansible", {})
    profiles = ansible.get("service_profiles") or []

    print("Request Status")
    print("--------------")
    print(f"Request ID      : {body.get('request_id')}")
    print(f"Operation       : {body.get('operation')}")
    print(f"Status          : {body.get('status')}")
    print(f"Requested by    : {body.get('requested_by')}")
    print(f"Updated         : {body.get('updated_at')}")
    print(f"VM count        : {len(vms)}")
    print(f"VM names        : {', '.join(vm_names[:6])}{_overflow_suffix(vm_names, 6)}")
    print(f"Ansible enabled : {_format_bool(ansible.get('enabled'))}")
    if ansible.get("enabled"):
        print(f"Playbook        : {ansible.get('playbook') or '-'}")
        print(f"Profiles        : {', '.join(profiles) if profiles else '-'}")
    print(f"Pipeline ID     : {body.get('gitlab_pipeline_id') or '-'}")
    print(f"Pipeline URL    : {body.get('gitlab_pipeline_url') or '-'}")
    print("")
    if body.get("gitlab_pipeline_id"):
        print(f"Next: moregard pipeline {body.get('request_id')}")


def _print_pipeline_summary(body: dict) -> None:
    print("Pipeline Status")
    print("---------------")
    print(f"Request ID      : {body.get('request_id')}")
    print(f"Request status  : {body.get('request_status')}")
    print(f"Pipeline status : {body.get('pipeline_status')}")
    apply_job_status = body.get("apply_job_status")
    if apply_job_status:
        print(f"Apply job       : {apply_job_status}")
    print(f"Pipeline ID     : {body.get('pipeline_id')}")
    print(f"Pipeline URL    : {body.get('pipeline_web_url') or '-'}")
    plan_summary = body.get("plan_summary") or {}
    if any(plan_summary.values()):
        print(
            "Plan summary    : "
            f"{plan_summary.get('create', 0)} to add, "
            f"{plan_summary.get('change', 0)} to change, "
            f"{plan_summary.get('destroy', 0)} to destroy"
        )
    print("")

    pipeline_status = body.get("pipeline_status")
    request_status = body.get("request_status")
    if request_status == "planned" and body.get("apply_available"):
        print(f"Next: moregard apply {body.get('request_id')} --requested-by <your-name>")
    elif pipeline_status in {"running", "pending", "created"}:
        print(f"Next: moregard pipeline {body.get('request_id')} --wait")
