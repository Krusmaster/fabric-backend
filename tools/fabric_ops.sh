#!/usr/bin/env bash
# OPS1: Fabric capacity and workspace chores for the maintainer, from the command line (docs/FABRIC-OPS.md).
#
# Runs in Azure Cloud Shell (bash) or anywhere with `az login` and jq, with the maintainer's own sign-in: no service
# principal, no stored token, no secret. It calls `az rest` (Fabric REST, https://api.fabric.microsoft.com/v1) and
# `az resource` (Azure Resource Manager, Microsoft.Fabric/capacities, api-version 2023-11-01) and never prints a token.
#
#   bash tools/fabric_ops.sh status [--workspace NAME|ID]
#   bash tools/fabric_ops.sh start CAPACITY [--apply]           # resume, wait until Active
#   bash tools/fabric_ops.sh stop CAPACITY [--apply]            # suspend, wait until Paused
#   bash tools/fabric_ops.sh assign WORKSPACE CAPACITY [--apply]
#   bash tools/fabric_ops.sh demo-ready WORKSPACE CAPACITY [--apply]   # start + assign + list the lakehouses
#   bash tools/fabric_ops.sh after-demo CAPACITY [--apply]      # suspend
#
# CAPACITY is the capacity's name (the Fabric display name, which is also its Azure resource name) or its Fabric id;
# the Azure resource is looked up in every subscription `az account list` shows, or given with --capacity-id
# /subscriptions/<sub>/resourceGroups/<rg>/providers/Microsoft.Fabric/capacities/<name>. WORKSPACE is a name or an id.
# A changing command prints the exact `az` command and runs it only with --apply. Options: --timeout SECONDS (default
# 600) and --poll SECONDS (default 15) for the wait.
set -euo pipefail

FABRIC="https://api.fabric.microsoft.com"
ARM_API="2023-11-01"
APPLY=0
PLANNED=0
TIMEOUT="${FABRIC_OPS_TIMEOUT:-600}"
POLL="${FABRIC_OPS_POLL:-15}"
WS_FILTER=""
CAPACITY_ARM_ID=""
ME="tools/fabric_ops.sh"

ERRF=$(mktemp)
trap 'rm -f "$ERRF"' EXIT

usage() { sed -n '8,13p' "$0" | sed 's/^# \{0,1\}//'; }
say() { printf '%s\n' "$*"; }
warn() { printf 'note: %s\n' "$*" >&2; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

redact() {   # never let anything that looks like a token reach the terminal
  sed -E -e 's/eyJ[A-Za-z0-9_-]{8,}(\.[A-Za-z0-9_-]+)*/<redacted>/g' -e 's/([Bb]earer )[^ "]+/\1<redacted>/g'
}

az_call() {   # az with stderr kept in $ERRF (for explain); stdout as az printed it
  az "$@" 2>"$ERRF"
}

explain() {   # $1 what failed, $2 what to do about a permission error; prints the az error, then the advice; exits
  local what=$1 perm=${2:-} text
  text=$(redact <"$ERRF" | grep -v '^\s*$' | head -n 12 || true)
  printf 'error: %s failed.\n' "$what" >&2
  [ -n "$text" ] && printf '%s\n' "$text" | sed 's/^/  az: /' >&2
  case "$text" in
    *AuthorizationFailed*|*InsufficientPrivileges*|*"Forbidden("*|*PrincipalNotAllowed*|*"does not have authorization"*)
      [ -n "$perm" ] && say "What to do: $perm" >&2 ;;
    *"az login"*|*AADSTS*|*"Unauthorized("*|*InvalidAuthenticationToken*|*TokenExpired*|*ExpiredAuthenticationToken*)
      say "What to do: sign in again with 'az login' (add --tenant <tenant> when the Fabric tenant is not your default)." >&2 ;;
    *CapacityNotActive*|*InvalidCapacityState*)
      say "What to do: the capacity is not running; start it first: bash $ME start <capacity> --apply" >&2 ;;
    *)
      [ -n "$perm" ] && say "If this is a permission error: $perm" >&2 ;;
  esac
  exit 1
}

shq() {   # quote an argument for display only when it needs it
  if [[ $1 =~ ^[A-Za-z0-9_./:=@,+-]+$ ]]; then printf '%s' "$1"; else printf "'%s'" "${1//\'/\'\\\'\'}"; fi
}

change() {   # change "what failed" "permission advice" az-args...: print the command; run it only with --apply
  local what=$1 perm=$2 a line="+ az"
  shift 2
  for a in "$@"; do line+=" $(shq "$a")"; done
  say "$line"
  PLANNED=$((PLANNED + 1))
  [ "$APPLY" = 1 ] || return 0
  az_call "$@" >/dev/null || explain "$what" "$perm"
}

nothing_changed() { [ "$APPLY" = 1 ] || [ "$PLANNED" = 0 ] || say "Nothing was changed. Run the same command with --apply to do it."; }

# ---------------------------------------------------------------- reads ----------------------------------------------

PERM_LIST="Fabric REST lists only the capacities you administer or may assign to, and the workspaces you are a member of."
PERM_POWER="resuming and suspending need Microsoft.Fabric/capacities/resume/action and /suspend/action on the capacity \
(Contributor on it in the Azure portal, or the custom role that deploy/demo-capacity-job.sh creates)."
PERM_ASSIGN="assigning needs the Admin role on the workspace and permission to assign workspaces to the capacity \
(a capacity admin, or a contributor in the capacity's settings in the Fabric admin portal)."
PERM_READ="listing items needs at least the Viewer role on the workspace."

fabric_list() {   # $1 = path under /v1 -> one JSON array of every page's .value (follows continuationUri)
  local url="$FABRIC/v1/$1" page all='[]'
  while [ -n "$url" ]; do
    page=$(az_call rest --method get --resource "$FABRIC" --url "$url" --output json) || explain "GET $url" "$PERM_LIST"
    all=$(jq -c --argjson a "$all" '$a + (.value // [])' <<<"$page")
    url=$(jq -r '.continuationUri // empty' <<<"$page")
  done
  printf '%s' "$all"
}

fabric_get() {   # $1 = path under /v1 -> the JSON object
  az_call rest --method get --resource "$FABRIC" --url "$FABRIC/v1/$1" --output json || explain "GET $FABRIC/v1/$1" "${2:-$PERM_READ}"
}

arm_capacities() {   # every Microsoft.Fabric/capacities resource in every enabled subscription you can see
  local subs out all='[]' sid sname
  subs=$(az_call account list --output json) || explain "az account list" ""
  while IFS=$'\t' read -r sid sname; do
    [ -n "$sid" ] || continue
    if ! out=$(az_call resource list --subscription "$sid" --resource-type Microsoft.Fabric/capacities --output json); then
      warn "could not list Fabric capacities in subscription '$sname'; skipped it."
      continue
    fi
    all=$(jq -c --argjson a "$all" --arg n "$sname" '$a + [.[] | {id, name, resourceGroup, subscription: $n}]' <<<"$out")
  done < <(jq -r '.[] | select((.state // "Enabled") == "Enabled") | [.id, .name] | @tsv' <<<"$subs")
  printf '%s' "$all"
}

arm_state() {   # $1 = ARM id -> properties.state
  local out
  out=$(az_call resource show --ids "$1" --output json) || explain "reading the capacity's state in Azure" "$PERM_POWER"
  jq -r '.properties.state // "Unknown"' <<<"$out"
}

find_one() {   # $1 = JSON array of Fabric objects, $2 = name or id -> the one object, or empty
  jq -c --arg w "$2" '[.[] | select(.id == $w or ((.displayName // "") | ascii_downcase) == ($w | ascii_downcase))] | .[0] // empty' <<<"$1"
}

fabric_capacity() {   # $1 = name or id -> {id, displayName, sku, state}
  local caps one
  caps=$(fabric_list capacities)
  one=$(find_one "$caps" "$1")
  [ -n "$one" ] && { printf '%s' "$one"; return; }
  die "no Fabric capacity '$1' among the ones you can see (GET /v1/capacities): $(jq -r '[.[].displayName] | join(", ") | if . == "" then "none" else . end' <<<"$caps").
What to do: check the name with 'bash $ME status'. $PERM_LIST"
}

fabric_workspace() {   # $1 = name or id -> {id, displayName, capacityId}
  local wss one
  wss=$(fabric_list workspaces)
  one=$(find_one "$wss" "$1")
  [ -n "$one" ] && { printf '%s' "$one"; return; }
  die "no workspace '$1' among the ones you are a member of (GET /v1/workspaces).
What to do: check the name with 'bash $ME status', or ask a workspace admin to add you."
}

arm_capacity() {   # $1 = name, Fabric id or ARM id -> {id, name, resourceGroup, subscription}
  local want=$1 all matches n caps one
  [ -n "$CAPACITY_ARM_ID" ] && want=$CAPACITY_ARM_ID
  case "$want" in
    /subscriptions/*/resourceGroups/*/providers/Microsoft.Fabric/capacities/*)
      jq -nc --arg id "$want" '{id: $id, name: ($id | split("/") | last), resourceGroup: ($id | split("/")[4]), subscription: ($id | split("/")[2])}'
      return ;;
  esac
  all=$(arm_capacities)
  matches=$(jq -c --arg w "$want" '[.[] | select((.name | ascii_downcase) == ($w | ascii_downcase))]' <<<"$all")
  if [ "$(jq length <<<"$matches")" = 0 ]; then   # a Fabric id: its display name is the Azure resource name
    caps=$(fabric_list capacities)
    one=$(jq -c --arg w "$want" '[.[] | select(.id == $w)] | .[0] // empty' <<<"$caps")
    [ -n "$one" ] && matches=$(jq -c --arg w "$(jq -r .displayName <<<"$one")" \
      '[.[] | select((.name | ascii_downcase) == ($w | ascii_downcase))]' <<<"$all")
  fi
  n=$(jq length <<<"$matches")
  if [ "$n" = 1 ]; then jq -c '.[0]' <<<"$matches"; return; fi
  if [ "$n" = 0 ]; then
    die "no Azure resource of type Microsoft.Fabric/capacities named '$1' in the subscriptions you can see (az account list): \
$(jq -r '[.[].name] | join(", ") | if . == "" then "none found" else "found " + . end' <<<"$all").
What to do: 'az login --tenant <tenant>' if the capacity is in another tenant, or pass its id with \
--capacity-id /subscriptions/<sub>/resourceGroups/<rg>/providers/Microsoft.Fabric/capacities/<name>."
  fi
  die "more than one capacity is named '$1':
$(jq -r '.[] | "  " + .id' <<<"$matches")
What to do: pass the one you mean with --capacity-id <id>."
}

# ---------------------------------------------------------------- commands -------------------------------------------

cmd_status() {
  local caps arm wss rows flagged
  caps=$(fabric_list capacities)
  arm=$(arm_capacities)
  wss=$(fabric_list workspaces)
  if [ -n "$WS_FILTER" ]; then
    wss=$(jq -c --arg w "$WS_FILTER" '[.[] | select(.id == $w or ((.displayName // "") | ascii_downcase) == ($w | ascii_downcase))]' <<<"$wss")
    [ "$(jq length <<<"$wss")" != 0 ] || die "no workspace '$WS_FILTER' among the ones you are a member of (GET /v1/workspaces)."
  fi
  say "Capacities"
  printf '  %-28s %-5s %-9s %-28s %s\n' NAME SKU STATE SUBSCRIPTION RESOURCE-GROUP
  rows=$(jq -r --argjson arm "$arm" '
    ($arm | map({key: (.name | ascii_downcase), value: .}) | from_entries) as $byname
    | (map(.displayName | ascii_downcase)) as $seen
    | (.[] | . as $c | ($byname[$c.displayName | ascii_downcase] // {}) as $r
        | [$c.displayName, ($c.sku // "?"), ($c.state // "?"), ($r.subscription // "(not found in Azure)"), ($r.resourceGroup // "-")]),
      ($arm[] | select((.name | ascii_downcase) as $n | $seen | index($n) | not)
        | [.name, "?", "(no Fabric access)", .subscription, .resourceGroup])
    | @tsv' <<<"$caps")
  while IFS=$'\t' read -r a b c d e; do
    if [ -n "$a" ]; then printf '  %-28s %-5s %-9s %-28s %s\n' "$a" "$b" "$c" "$d" "$e"; fi
  done <<<"$rows"
  say ""
  say "Workspaces"
  printf '  %-34s %-28s %s\n' WORKSPACE CAPACITY NOTE
  rows=$(jq -r --argjson caps "$caps" '
    ($caps | map({key: .id, value: .}) | from_entries) as $byid
    | .[] | ($byid[.capacityId // ""] // null) as $c
    | [.displayName,
       (if .capacityId == null then "(none)" elif $c == null then "(not visible to you)" else $c.displayName end),
       (if .capacityId == null then "no Fabric capacity"
        elif $c == null then "you are not an admin or contributor of its capacity"
        elif $c.state != "Active" then "INACTIVE CAPACITY (" + $c.state + ")" else "" end)]
    | @tsv' <<<"$wss")
  while IFS=$'\t' read -r a b c; do
    if [ -n "$a" ]; then printf '  %-34s %-28s %s\n' "$a" "$b" "$c"; fi
  done <<<"$rows"
  flagged=$(jq -r --argjson caps "$caps" '
    ($caps | map({key: .id, value: .}) | from_entries) as $byid
    | [.[] | ($byid[.capacityId // ""] // null) | select(. != null and .state != "Active") | .displayName] | unique | .[]' <<<"$wss")
  if [ -n "$flagged" ]; then
    say ""
    while read -r c; do say "Capacity $c is not Active; its workspaces do not run. To start it: bash $ME start $c --apply"; done <<<"$flagged"
  fi
}

wait_arm() {   # $1 ARM id, $2.. the states that end the wait
  local id=$1 state deadline=$((SECONDS + TIMEOUT))
  shift
  while :; do
    state=$(arm_state "$id")
    case " $* " in *" $state "*) say "Capacity is $state."; return 0 ;; esac
    [ "$state" = Failed ] && die "the capacity is in state Failed. What to do: look at it in the Azure portal (Activity log)."
    (( SECONDS < deadline )) || die "the capacity is still $state after ${TIMEOUT}s. What to do: check again with 'bash $ME status' or wait longer with --timeout."
    say "  ... $state; checking again in ${POLL}s"
    sleep "$POLL"
  done
}

wait_fabric_active() {   # $1 Fabric capacity id: Fabric REST may say Inactive for a little while after Azure says Active
  local id=$1 state deadline=$((SECONDS + TIMEOUT))
  while :; do
    state=$(fabric_list capacities | jq -r --arg i "$id" '[.[] | select(.id == $i)][0].state // "Unknown"')
    [ "$state" = Active ] && { say "Fabric sees the capacity as Active."; return 0; }
    (( SECONDS < deadline )) || die "Fabric still sees the capacity as $state after ${TIMEOUT}s. What to do: run 'bash $ME status' in a minute."
    say "  ... Fabric says $state; checking again in ${POLL}s"
    sleep "$POLL"
  done
}

power() {   # $1 resume|suspend, $2 capacity
  local action=$1 cap arm_id state
  cap=$(arm_capacity "$2")
  arm_id=$(jq -r .id <<<"$cap")
  state=$(arm_state "$arm_id")
  say "Capacity $(jq -r .name <<<"$cap") (subscription $(jq -r .subscription <<<"$cap"), resource group $(jq -r .resourceGroup <<<"$cap")): $state"
  if [ "$action" = resume ]; then
    [ "$state" = Active ] && { say "Already Active; nothing to do."; return 0; }
  else
    case "$state" in Paused|Suspended) say "Already $state; nothing to do."; return 0 ;; esac
  fi
  change "$action of the capacity" "$PERM_POWER" resource invoke-action --action "$action" --api-version "$ARM_API" --ids "$arm_id"
  if [ "$APPLY" = 1 ]; then
    if [ "$action" = resume ]; then wait_arm "$arm_id" Active; else wait_arm "$arm_id" Paused Suspended; fi
  fi
}

cmd_assign() {   # $1 workspace, $2 capacity
  local ws cap ws_id cap_id now now_name
  ws=$(fabric_workspace "$1")
  cap=$(fabric_capacity "$2")
  ws_id=$(jq -r .id <<<"$ws"); cap_id=$(jq -r .id <<<"$cap")
  now=$(jq -r '.capacityId // ""' <<<"$ws")
  now_name=$(fabric_list capacities | jq -r --arg i "$now" 'if $i == "" then "(none)" else
    ([.[] | select(.id == $i) | .displayName][0] // ($i + ", not visible to you")) end')
  say "Workspace $(jq -r .displayName <<<"$ws") is on capacity $now_name; target $(jq -r .displayName <<<"$cap") ($cap_id, $(jq -r .state <<<"$cap"))."
  if [ "$now" = "$cap_id" ]; then say "Already on that capacity; nothing to do."; return 0; fi
  [ "$(jq -r .state <<<"$cap")" = Active ] || [ "$APPLY" = 0 ] || \
    warn "the capacity is $(jq -r .state <<<"$cap") in Fabric; the workspace's items will not run until it is started."
  change "assigning the workspace to the capacity" "$PERM_ASSIGN" rest --method post --resource "$FABRIC" \
    --url "$FABRIC/v1/workspaces/$ws_id/assignToCapacity" --body "{\"capacityId\":\"$cap_id\"}"
  if [ "$APPLY" = 1 ]; then
    now=$(fabric_get "workspaces/$ws_id" "$PERM_ASSIGN" | jq -r '.capacityId // ""')
    [ "$now" = "$cap_id" ] || die "Fabric accepted the request but the workspace reports capacity '${now:-none}'. What to do: run 'bash $ME status' in a minute."
    say "Workspace is now on $(jq -r .displayName <<<"$cap")."
  fi
}

smoke() {   # $1 workspace id: the lakehouses, read through Fabric REST
  local out n
  out=$(fabric_list "workspaces/$1/lakehouses")
  n=$(jq length <<<"$out")
  say "Smoke check (GET /v1/workspaces/<id>/lakehouses): $n lakehouse(s)."
  jq -r '.[] | "  " + .displayName + (if .properties.sqlEndpointProperties.provisioningStatus then
    " (SQL endpoint " + .properties.sqlEndpointProperties.provisioningStatus + ")" else "" end)' <<<"$out"
  [ "$n" != 0 ] || warn "the workspace has no lakehouse; a demo that reads tables has nothing to read."
}

cmd_demo_ready() {   # $1 workspace, $2 capacity
  local ws cap state ws_on cap_id
  ws=$(fabric_workspace "$1")
  cap=$(fabric_capacity "$2")
  cap_id=$(jq -r .id <<<"$cap")
  say "1. Start the capacity"
  power resume "$(jq -r .displayName <<<"$cap")"
  [ "$APPLY" = 1 ] && wait_fabric_active "$cap_id"
  say "2. Assign the workspace"
  cmd_assign "$(jq -r .id <<<"$ws")" "$cap_id"
  say "3. Smoke check"
  state=$(fabric_capacity "$cap_id" | jq -r .state)
  ws_on=$(fabric_workspace "$(jq -r .id <<<"$ws")" | jq -r '.capacityId // ""')
  if [ "$state" = Active ] && [ "$ws_on" = "$cap_id" ]; then
    smoke "$(jq -r .id <<<"$ws")"
    say "Ready: the workspace is on an Active capacity."
  else
    say "Skipped until the capacity is Active and the workspace is on it (after --apply)."
    nothing_changed
  fi
}

cmd_after_demo() {   # $1 capacity
  local caps wss one on
  caps=$(fabric_list capacities)
  one=$(find_one "$caps" "$1")
  if [ -n "$one" ]; then
    wss=$(fabric_list workspaces)
    on=$(jq -r --arg i "$(jq -r .id <<<"$one")" '[.[] | select(.capacityId == $i) | .displayName] | join(", ")' <<<"$wss")
    [ -n "$on" ] && say "Workspaces on this capacity, which stop running while it is paused: $on"
  fi
  power suspend "$1"
  [ "$APPLY" = 1 ] || nothing_changed
}

# ---------------------------------------------------------------- main -----------------------------------------------

CMD="${1:-}"
[ $# -gt 0 ] && shift
ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --apply) APPLY=1 ;;
    --workspace) WS_FILTER="${2:?--workspace needs a name or id}"; shift ;;
    --capacity-id) CAPACITY_ARM_ID="${2:?--capacity-id needs an Azure resource id}"; shift ;;
    --timeout) TIMEOUT="${2:?--timeout needs seconds}"; shift ;;
    --poll) POLL="${2:?--poll needs seconds}"; shift ;;
    -h|--help) usage; exit 0 ;;
    -*) usage >&2; die "unknown option $1" ;;
    *) ARGS+=("$1") ;;
  esac
  shift
done
[[ $TIMEOUT =~ ^[0-9]+$ && $POLL =~ ^[0-9]+$ ]] || die "--timeout and --poll take whole seconds."

need() { [ "${#ARGS[@]}" = "$1" ] || { usage >&2; die "$CMD takes $2."; }; }
case "$CMD" in
  status) need 0 "no argument (and --workspace NAME|ID)" ;;
  start|stop|after-demo) need 1 "CAPACITY" ;;
  assign|demo-ready) need 2 "WORKSPACE CAPACITY" ;;
  -h|--help|help) usage; exit 0 ;;
  *) usage >&2; die "unknown command '${CMD}'." ;;
esac
command -v az >/dev/null || die "az (Azure CLI) is not installed. What to do: run this in Azure Cloud Shell, or install the Azure CLI."
command -v jq >/dev/null || die "jq is not installed. What to do: run this in Azure Cloud Shell, or install jq."
az_call account show --output none || explain "az account show (are you signed in?)" "sign in with 'az login'."

case "$CMD" in
  status) cmd_status ;;
  start) power resume "${ARGS[0]}"; nothing_changed ;;
  stop) power suspend "${ARGS[0]}"; nothing_changed ;;
  assign) cmd_assign "${ARGS[0]}" "${ARGS[1]}"; nothing_changed ;;
  demo-ready) cmd_demo_ready "${ARGS[0]}" "${ARGS[1]}" ;;
  after-demo) cmd_after_demo "${ARGS[0]}" ;;
esac
