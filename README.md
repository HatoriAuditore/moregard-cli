# Moregard CLI

`moregard` is a terminal-first client for the VM orchestration backend API.

It is intended for operators who need a convenient interface for:

- viewing known virtual machines
- creating one or more VM requests
- updating existing VM definitions
- deleting a managed VM through a controlled workflow
- applying saved requests
- checking request and pipeline status
- checking backend health
- running Ansible without a Terraform change

## Main features

- command-based CLI
- built-in `help` topics
- interactive creation and update flows
- multi-VM request generation through `multiply`
- human-friendly VM config output
- optional raw JSON output
- shell completion for `moregard`

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e .
```

## Environment

Set the backend API URL:

```bash
export VM_ORCH_API_BASE_URL=http://127.0.0.1:8000
```

If your shell environment uses an HTTP proxy, also set:

```bash
export NO_PROXY=127.0.0.1,localhost
export no_proxy=127.0.0.1,localhost
```

## Optional alias

If you want a shorter shell command in your current checkout:

```bash
export PATH="$PWD/.venv/bin:$PATH"
alias moregard='vm-orchestrator-cli'
source "$PWD/completions/moregard.bash"
```

## Core commands

### General help

```bash
moregard help
moregard help create
moregard help multiply
moregard help update
moregard help ansible
moregard help requests
```

### Inspect infrastructure

```bash
moregard show
moregard show config vm-01
moregard show config vm-01 --json
moregard show requests
moregard show request REQ-20260515-001
```

### Create a request

Interactive create:

```bash
moregard create
```

Preview only:

```bash
moregard preview
```

### Create several similar VMs

```bash
moregard multiply
```

This command builds one request for several similar machines and auto-generates names and IP addresses.

### Update an existing VM

Interactive update:

```bash
moregard update vm-01
```

Flag-based update:

```bash
moregard update vm-01 --ram-mb 4096 --cpu 4
```

### Apply and track requests

```bash
moregard status REQ-20260515-001
moregard pipeline REQ-20260515-001
moregard pipeline REQ-20260515-001 --wait
moregard apply REQ-20260515-001 --requested-by operator
```

### Health and controlled delete

```bash
moregard health
moregard delete vm-01
```

### Run Ansible directly

Interactive playbook choice:

```bash
moregard ansible-run vm-01
```

Explicit bootstrap:

```bash
moregard ansible-run vm-01 --playbook playbooks/bootstrap_linux.yml
```

Service profile example:

```bash
moregard ansible-run vm-01 --playbook playbooks/site.yml --service-profile ftp
```

## Completion

The repository includes bash completion in:

```text
completions/moregard.bash
```

Load it with:

```bash
source "$HOME/vm-orchestrator-cli/completions/moregard.bash"
```

## Examples

Sanitized example request files live in `examples/`.

Replace placeholder values with environment-specific VM names, addresses, and project paths before using them.
