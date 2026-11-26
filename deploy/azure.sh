#!/usr/bin/env bash
# Deploy the Proofline public demo to Azure Container Apps (S6, D-076). Run from the repository root after `az login`:
#   GEMINI_API_KEY=... [MRF_GITHUB_REPO=owner/sandbox MRF_GITHUB_TOKEN=...] deploy/azure.sh
# Re-running it rebuilds and redeploys the image. deploy/teardown.sh deletes everything it created.
set -euo pipefail

RG=${RG:-proofline-demo}
LOCATION=${LOCATION:-francecentral}        # Azure for Students allows only some regions (here: FR, DE, NO, DK, BE)
SUFFIX=${SUFFIX:-$(az account show --query id -o tsv | tr -d '-' | cut -c1-8)}
ACR=${ACR:-proofline${SUFFIX}}             # registry and storage names are global, so they carry a suffix
STORAGE=${STORAGE:-proofline${SUFFIX}}
SHARE=workspaces
CAE=${CAE:-proofline-env}
APP=${APP:-proofline}
TAG=${TAG:-$(git rev-parse --short HEAD)-$(date +%Y%m%d%H%M)}
: "${GEMINI_API_KEY:?set GEMINI_API_KEY (live reviews)}"
MRF_GITHUB_REPO=${MRF_GITHUB_REPO:-}       # optional: the sandbox repo for "Open issue", never the team repo
MRF_GITHUB_TOKEN=${MRF_GITHUB_TOKEN:-none}  # a token for the sandbox repo only; "none" leaves issues off

az extension add --name containerapp --upgrade --only-show-errors
for ns in Microsoft.App Microsoft.OperationalInsights Microsoft.ContainerRegistry Microsoft.Storage; do
  az provider register --namespace "$ns" --wait    # a new subscription must register each service once
done

az group create -n "$RG" -l "$LOCATION" -o none
az acr create -g "$RG" -n "$ACR" --sku Basic --admin-enabled true -o none
az acr login -n "$ACR"
IMAGE="$ACR.azurecr.io/proofline:$TAG"
docker buildx build --platform linux/amd64 --push --build-context demobank=../proofline-demo-bank -t "$IMAGE" .

az storage account create -g "$RG" -n "$STORAGE" -l "$LOCATION" --sku Standard_LRS --kind StorageV2 -o none
az storage share-rm create -g "$RG" --storage-account "$STORAGE" -n "$SHARE" --quota 5 -o none
STORAGE_KEY=$(az storage account keys list -g "$RG" -n "$STORAGE" --query '[0].value' -o tsv)

# A standard environment: the CLI's default "Express" mode cannot mount Azure Files
MODE=$(az containerapp env show -g "$RG" -n "$CAE" --query properties.environmentMode -o tsv 2>/dev/null || true)
if [ "$MODE" = "Express" ]; then az containerapp env delete -g "$RG" -n "$CAE" --yes -o none; MODE=""; fi
[ -n "$MODE" ] || az containerapp env create -g "$RG" -n "$CAE" -l "$LOCATION" --environment-mode WorkloadProfiles -o none
az containerapp env storage set -g "$RG" -n "$CAE" --storage-name "$SHARE" --azure-file-account-name "$STORAGE" \
  --azure-file-account-key "$STORAGE_KEY" --azure-file-share-name "$SHARE" --access-mode ReadWrite -o none

ACR_PASSWORD=$(az acr credential show -n "$ACR" --query 'passwords[0].value' -o tsv)
ENV_ID=$(az containerapp env show -g "$RG" -n "$CAE" --query id -o tsv)
SPEC=$(mktemp)
cat > "$SPEC" <<JSON
{
  "location": "$LOCATION",
  "properties": {
    "managedEnvironmentId": "$ENV_ID",
    "configuration": {
      "ingress": {"external": true, "targetPort": 8000, "transport": "auto"},
      "registries": [{"server": "$ACR.azurecr.io", "username": "$ACR", "passwordSecretRef": "acr-password"}],
      "secrets": [
        {"name": "acr-password", "value": "$ACR_PASSWORD"},
        {"name": "gemini-key", "value": "$GEMINI_API_KEY"},
        {"name": "github-token", "value": "$MRF_GITHUB_TOKEN"}
      ]
    },
    "template": {
      "scale": {"minReplicas": 1, "maxReplicas": 1},
      "containers": [{
        "name": "proofline",
        "image": "$IMAGE",
        "resources": {"cpu": 1.0, "memory": "2Gi"},
        "env": [
          {"name": "GEMINI_API_KEY", "secretRef": "gemini-key"},
          {"name": "MRF_GITHUB_TOKEN", "secretRef": "github-token"},
          {"name": "MRF_GITHUB_REPO", "value": "$MRF_GITHUB_REPO"},
          {"name": "MRF_DAILY_LIVE_CAP", "value": "${MRF_DAILY_LIVE_CAP:-10}"}
        ],
        "volumeMounts": [{"volumeName": "workspaces", "mountPath": "/data/workspaces"}],
        "probes": [{"type": "Liveness", "httpGet": {"path": "/api/workspace", "port": 8000},
                    "initialDelaySeconds": 20, "periodSeconds": 30}]
      }],
      "volumes": [{"name": "workspaces", "storageType": "AzureFile", "storageName": "$SHARE",
                   "mountOptions": "dir_mode=0777,file_mode=0777,uid=10001,gid=10001,nobrl"}]
    }
  }
}
JSON
# The containerapp extension's preview API rejects every spec ("could not be converted to System.Boolean"), so
# create or update through the stable API. One replica: workspaces use SQLite files; nobrl: SQLite on SMB.
APP_URL="https://management.azure.com$(az group show -n "$RG" --query id -o tsv)/providers/Microsoft.App/containerApps/$APP?api-version=2025-01-01"
az rest --method put --url "$APP_URL" --body @"$SPEC" -o none
rm -f "$SPEC"
until [ "$(az rest --method get --url "$APP_URL" --query properties.provisioningState -o tsv)" != "InProgress" ]; do sleep 10; done
echo "https://$(az rest --method get --url "$APP_URL" --query properties.configuration.ingress.fqdn -o tsv)"
