#!/usr/bin/env bash
# CA1: capacity on demand for the demo Fabric capacity (docs/DEMO-CAPACITY-ON-DEMAND.md).
#
# The maintainer runs this, in Cloud Shell (bash) or with `az login`; no round and no workflow runs it. Without
# --apply it only prints the commands it would run, with the values it read; with --apply it runs them. Every step can
# be run again: what exists already is left as it is.
#
#   RG=<resource group of the container app> APP=<container app> \
#   CAPACITY_ID=/subscriptions/<sub>/resourceGroups/<rg>/providers/Microsoft.Fabric/capacities/<name> \
#   WORKSPACES="<demo workspace id>,<demo workspace name>" \
#   bash deploy/demo-capacity-job.sh [--apply]
#
# What it does:
#   1. a custom role "Krusgraph demo capacity on demand": Microsoft.Fabric/capacities/read, /suspend/action and
#      /resume/action, nothing else, assignable in the capacity's resource group only;
#   2. that role for the container app's own (user-assigned) identity, on the one capacity resource;
#   3. the app settings KRUSGRAPH_DEMO_CAPACITY_ID and KRUSGRAPH_DEMO_CAPACITY_WORKSPACES on the app (a new revision);
#   4. a Container Apps job JOB (default krusgraph-demo-idle) in the app's environment, every 10 minutes (UTC), with the
#      app's image, registry and identity, running `python -m fabric_backend.capacity_idle`.
# It never resumes or suspends the capacity itself.
set -euo pipefail

APPLY=0
[ "${1:-}" = "--apply" ] && APPLY=1
: "${RG:?set RG}" "${APP:?set APP}" "${CAPACITY_ID:?set CAPACITY_ID}" "${WORKSPACES:?set WORKSPACES}"
JOB="${JOB:-krusgraph-demo-idle}"
IDLE_MINUTES="${IDLE_MINUTES:-30}"
ROLE="Krusgraph demo capacity on demand"

case "$CAPACITY_ID" in
  /subscriptions/*/resourceGroups/*/providers/Microsoft.Fabric/capacities/*) ;;
  *) echo "CAPACITY_ID must be the capacity's ARM resource id (az resource list --resource-type Microsoft.Fabric/capacities --query [].id)"; exit 2 ;;
esac
CAP_RG_SCOPE="${CAPACITY_ID%/providers/Microsoft.Fabric/capacities/*}"

run() {                     # print the command; run it only with --apply
  printf '+'; printf ' %q' "$@"; printf '\n'
  if [ "$APPLY" = 1 ]; then "$@"; fi
}

# What the app runs as, and where its records are (read only).
ENV_ID=$(az containerapp show -n "$APP" -g "$RG" --query properties.environmentId -o tsv)
IMAGE=$(az containerapp show -n "$APP" -g "$RG" --query "properties.template.containers[0].image" -o tsv)
REGISTRY=$(az containerapp show -n "$APP" -g "$RG" --query "properties.configuration.registries[0].server" -o tsv)
IDENTITY_ID=$(az containerapp show -n "$APP" -g "$RG" --query "properties.configuration.registries[0].identity" -o tsv)
PRINCIPAL=$(az identity show --ids "$IDENTITY_ID" --query principalId -o tsv)
CLIENT=$(az identity show --ids "$IDENTITY_ID" --query clientId -o tsv)
STORE=$(az containerapp show -n "$APP" -g "$RG" \
  --query "properties.template.containers[0].env[?name=='KRUSGRAPH_REGISTRATION_STORE'].value | [0]" -o tsv)
case "$STORE" in
  https://*.table.core.windows.net/*) ;;
  *) echo "The app has no Table Storage in KRUSGRAPH_REGISTRATION_STORE; the idle job needs the same store as the app."; exit 2 ;;
esac
echo "app $APP, image $IMAGE, identity $IDENTITY_ID, store $STORE"

# 0. The three operations exist under these names (read only).
az provider operation show --namespace Microsoft.Fabric \
  --query "resourceTypes[?name=='capacities'].operations[].name" -o tsv | grep -E 'capacities/(read|suspend/action|resume/action)$'

# 1. The role: read, suspend and resume of Fabric capacities, nothing else.
if [ -z "$(az role definition list --custom-role-only true --name "$ROLE" --query [0].id -o tsv)" ]; then
  DEF=$(mktemp)
  cat > "$DEF" <<JSON
{"Name": "$ROLE", "IsCustom": true,
 "Description": "Read, suspend and resume a Fabric capacity (Krusgraph's demo capacity on demand).",
 "Actions": ["Microsoft.Fabric/capacities/read", "Microsoft.Fabric/capacities/suspend/action",
             "Microsoft.Fabric/capacities/resume/action"],
 "NotActions": [], "DataActions": [], "NotDataActions": [], "AssignableScopes": ["$CAP_RG_SCOPE"]}
JSON
  run az role definition create --role-definition "@$DEF" --output none
fi

# 2. For the app's identity, on the one capacity (not its resource group, not the subscription).
run az role assignment create --assignee-object-id "$PRINCIPAL" --assignee-principal-type ServicePrincipal \
  --role "$ROLE" --scope "$CAPACITY_ID" --output none

# 3. The app's settings (a new revision; deploy/krusgraph.sh carries them over like the other hand-set values).
run az containerapp update -n "$APP" -g "$RG" --set-env-vars \
  "KRUSGRAPH_DEMO_CAPACITY_ID=$CAPACITY_ID" "KRUSGRAPH_DEMO_CAPACITY_WORKSPACES=$WORKSPACES" \
  "KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES=$IDLE_MINUTES" "AZURE_CLIENT_ID=$CLIENT" --output none

# 4. The idle job, every 10 minutes, the same image, registry and identity as the app.
if [ -z "$(az containerapp job show -n "$JOB" -g "$RG" --query id -o tsv 2>/dev/null)" ]; then
  run az containerapp job create -n "$JOB" -g "$RG" --environment "$ENV_ID" \
    --trigger-type Schedule --cron-expression "*/10 * * * *" \
    --replica-timeout 120 --replica-retry-limit 0 --replica-completion-count 1 --parallelism 1 \
    --image "$IMAGE" --registry-server "$REGISTRY" --registry-identity "$IDENTITY_ID" --mi-user-assigned "$IDENTITY_ID" \
    --cpu 0.25 --memory 0.5Gi --command python --args "-m" "fabric_backend.capacity_idle" \
    --env-vars "AZURE_CLIENT_ID=$CLIENT" "KRUSGRAPH_REGISTRATION_STORE=$STORE" \
      "KRUSGRAPH_DEMO_CAPACITY_ID=$CAPACITY_ID" "KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES=$IDLE_MINUTES" --output none
else
  run az containerapp job update -n "$JOB" -g "$RG" --image "$IMAGE" \
    --set-env-vars "AZURE_CLIENT_ID=$CLIENT" "KRUSGRAPH_REGISTRATION_STORE=$STORE" \
      "KRUSGRAPH_DEMO_CAPACITY_ID=$CAPACITY_ID" "KRUSGRAPH_DEMO_CAPACITY_IDLE_MINUTES=$IDLE_MINUTES" --output none
fi
[ "$APPLY" = 1 ] || echo "Nothing was changed. Run again with --apply to run the commands above."
