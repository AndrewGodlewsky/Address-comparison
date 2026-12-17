# Address comparison API

One HTTPS POST compares one candidate pair. The Azure function calls the [same scorer](../address_match/__init__.py) as the CLI. It has no database and makes no outbound calls for scoring. Your application decides what to accept or review.

## Request and response

```http
POST /api/v1/compare HTTP/1.1
Host: <your-function-host>
Content-Type: application/json
x-functions-key: <function-specific-key>

{
  "left": "45 N Maple St Apt 4B, Boston MA 02108",
  "right": "45 North Maple Street, Boston MA 02108",
  "country": "US"
}
```

```json
{
  "score": 82.0,
  "confidence": 64.9572,
  "prior": 0.5,
  "street_similarity": 1.0,
  "factors": {"unit_missing": 0.82}
}
```

- `left` and `right` are required nonblank strings, up to 512 characters each. Send UTF-8 JSON up to 16 KiB.
- Supply `country` for both addresses when possible. Optional `left_country` and `right_country` override that hint. Supported codes are `AU BR CA CH CN DE ES FR GB IT NL NZ US`. Use `"country": "CN"` for [mainland Chinese and English pairs](../address_match/README.md#mainland-china). The parser can also detect a country at the end of an address.
- `prior` is the expected fraction of matches among the pairs sent to the API, strictly between 0 and 1. It defaults to 0.5. For a candidate pool with one match per hundred pairs, send `0.01`. The example then returns 1.838% confidence. See [benchmark tradeoffs](../benchmarks/CALIBRATION.md#what-a-cutoff-would-do).
- Use `confidence` (0–100) for decisions. A valid request returns HTTP 200 even if confidence is `null`. Route those pairs to review. A missing estimate means parsing failed or the countries conflicted. `score` is the raw evidence score, `factors` lists its multipliers and `street_similarity` ranges from 0 to 1 when available.
- Handler errors return `{"error":"..."}` with HTTP 400 for invalid fields or JSON, 413 for oversized bodies and 415 for other content types. Check the HTTP status first. Authentication errors can come directly from Azure.

## Test and package

From the repository root, use [uv](https://docs.astral.sh/uv/) and Python 3.13. The Azure SDK is optional for library users.

```powershell
uv run --locked --python 3.13 --group api python -m unittest api.check_api -v
$stage = uv run --locked --python 3.13 --group api python -m api.build
```

The tests invoke the registered handler through the Azure SDK. Each build creates a fresh directory under `.cache/` with only the host configuration, handler, scorer, model and locked runtime requirements. Run the build again after changes. Publish only that directory.

## Deploy to Azure

These steps create billable resources. Use [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) and [Functions Core Tools v4](https://learn.microsoft.com/azure/azure-functions/functions-run-local) in PowerShell. Choose a [Flex Consumption region](https://learn.microsoft.com/azure/azure-functions/flex-consumption-how-to) permitted for your address data, globally unique names and a dedicated app. Publishing replaces that app's code.

```powershell
az login
az account set --subscription "<subscription-id>"
$region = "<region>"
$group = "rg-address-comparison"
$storage = "<unique-lowercase-alphanumeric-name>"
$app = "<unique-function-app-name>"
az group create --name $group --location $region
az storage account create --resource-group $group --name $storage --location $region --sku Standard_LRS --kind StorageV2
az functionapp create --resource-group $group --name $app --storage-account $storage --flexconsumption-location $region --runtime python --runtime-version 3.13
az functionapp update --resource-group $group --name $app --set httpsOnly=true --output none
$hostname = az functionapp show --resource-group $group --name $app --query defaultHostName --output tsv
```

After the commands succeed, publish the staged files. Core Tools uses a [remote build](https://learn.microsoft.com/azure/azure-functions/python-build-options) to install the Linux dependencies.

```powershell
Push-Location -LiteralPath $stage -ErrorAction Stop
try { func azure functionapp publish $app --python } finally { Pop-Location }
```

Create a [function-specific key](https://learn.microsoft.com/azure/azure-functions/function-keys-how-to) for `CompareAddresses`. Supply it securely as `ADDRESS_FUNCTION_KEY` in the caller's environment. Keep keys out of URLs, source control and browser code. For user-facing apps, use an authenticated backend or configure [Microsoft Entra ID](https://learn.microsoft.com/azure/azure-functions/security-concepts). Keep request bodies and credentials out of logs and review cloud telemetry settings.

```powershell
$uri = "https://$hostname/api/v1/compare"
$pair = @{ left = "45 N Maple St Apt 4B, Boston MA 02108"; right = "45 North Maple Street, Boston MA 02108"; country = "US" }
Invoke-RestMethod -Method Post -Uri $uri -ContentType "application/json" -Body ($pair | ConvertTo-Json) -Headers @{ "x-functions-key" = $env:ADDRESS_FUNCTION_KEY }
```

Verify the sample response and confirm that the same request without credentials is rejected before sending real addresses.

## Power Automate

Save a copy of [openapi.json](openapi.json) with the deployed hostname, then [import it as a custom connector](https://learn.microsoft.com/connectors/custom-connectors/define-openapi-definition). Enter the function key when creating the connection. Map the two address fields to **Compare two addresses** and check for null confidence before applying a numeric threshold. Restrict access to flow run history and enable secure inputs and outputs for actions handling addresses.

```powershell
(Get-Content api/openapi.json -Raw).Replace("replace-me.azurewebsites.net", $hostname) | Set-Content .cache/connector.json -Encoding utf8
```
