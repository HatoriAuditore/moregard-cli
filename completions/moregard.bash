_moregard_completion() {
  local cur prev words cword
  _init_completion || return

  local commands="health help show preview create delete multiply update status pipeline apply ansible-run"
  local help_topics="overview create delete multiply update ansible requests"
  local show_commands="config requests request"
  local playbooks="playbooks/bootstrap_linux.yml playbooks/site.yml"
  local vm_names=""

  if command -v vm-orchestrator-cli >/dev/null 2>&1; then
    vm_names="$(vm-orchestrator-cli show 2>/dev/null | awk 'NR>2 {print $1}')"
  fi

  case "${prev}" in
    show)
      COMPREPLY=( $(compgen -W "${show_commands}" -- "${cur}") )
      return
      ;;
    help)
      COMPREPLY=( $(compgen -W "${help_topics}" -- "${cur}") )
      return
      ;;
    config|update|delete|ansible-run)
      COMPREPLY=( $(compgen -W "${vm_names}" -- "${cur}") )
      return
      ;;
    --playbook)
      COMPREPLY=( $(compgen -W "${playbooks}" -- "${cur}") )
      return
      ;;
  esac

  if [[ ${cword} -eq 1 ]]; then
    COMPREPLY=( $(compgen -W "${commands}" -- "${cur}") )
    return
  fi

  case "${words[1]}" in
    show)
      if [[ ${cword} -eq 2 ]]; then
        COMPREPLY=( $(compgen -W "${show_commands}" -- "${cur}") )
      elif [[ ${words[2]} == "config" ]]; then
        if [[ ${cword} -eq 3 ]]; then
          COMPREPLY=( $(compgen -W "${vm_names}" -- "${cur}") )
        else
          COMPREPLY=( $(compgen -W "--json --base-url" -- "${cur}") )
        fi
      else
        COMPREPLY=( $(compgen -W "--base-url" -- "${cur}") )
      fi
      ;;
    help)
      COMPREPLY=( $(compgen -W "${help_topics}" -- "${cur}") )
      ;;
    update)
      if [[ ${cword} -eq 2 ]]; then
        COMPREPLY=( $(compgen -W "${vm_names}" -- "${cur}") )
      else
        COMPREPLY=( $(compgen -W "--requested-by --cpu --ram-mb --root-disk-gb --network --ipv4-address --ipv4-gateway --playbook --service-profile --output-file --wait --interval --max-polls --base-url" -- "${cur}") )
      fi
      ;;
    delete)
      if [[ ${cword} -eq 2 ]]; then
        COMPREPLY=( $(compgen -W "${vm_names}" -- "${cur}") )
      else
        COMPREPLY=( $(compgen -W "--requested-by --yes --output-file --wait --interval --max-polls --base-url" -- "${cur}") )
      fi
      ;;
    ansible-run)
      if [[ ${cword} -eq 2 ]]; then
        COMPREPLY=( $(compgen -W "${vm_names}" -- "${cur}") )
      else
        COMPREPLY=( $(compgen -W "--playbook --requested-by --limit --project-path --ref --service-profile --base-url" -- "${cur}") )
      fi
      ;;
    create|preview)
      COMPREPLY=( $(compgen -W "--request-file --output-file --replace-all --base-url --wait --interval --max-polls" -- "${cur}") )
      ;;
    multiply)
      COMPREPLY=( $(compgen -W "--output-file --replace-all --base-url --wait --interval --max-polls" -- "${cur}") )
      ;;
    status)
      COMPREPLY=( $(compgen -W "--base-url --json" -- "${cur}") )
      ;;
    pipeline)
      COMPREPLY=( $(compgen -W "--base-url --json --wait --interval --max-polls" -- "${cur}") )
      ;;
    apply)
      COMPREPLY=( $(compgen -W "--requested-by --wait --interval --max-polls --base-url" -- "${cur}") )
      ;;
    health)
      COMPREPLY=( $(compgen -W "--base-url" -- "${cur}") )
      ;;
  esac
}

complete -F _moregard_completion moregard
complete -F _moregard_completion vm-orchestrator-cli
