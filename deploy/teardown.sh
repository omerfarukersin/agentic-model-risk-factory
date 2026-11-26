#!/usr/bin/env bash
# Delete everything deploy/azure.sh created: the whole resource group (app, registry, storage, workspaces).
set -euo pipefail
RG=${RG:-proofline-demo}
az group delete -n "$RG" --yes --no-wait
echo "Deleting resource group $RG (takes a few minutes); check with: az group show -n $RG"
