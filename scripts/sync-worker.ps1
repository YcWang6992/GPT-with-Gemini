# Run under the account that owns this bridge and its Wrangler login.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Bridge,
    [Parameter(Mandatory)][string]$Project,
    [Parameter(Mandatory)][string]$WorkspaceId,
    [Parameter(Mandatory)][string]$WorkerUrl,
    [Parameter(Mandatory)][string]$Config
)
$ErrorActionPreference = 'Stop'
function Get-TunnelOrigin {
    $binding = & node $Bridge start --tunnel -w $Project --json | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or !$binding.ok -or $binding.workspaceId -cne $WorkspaceId) {
        throw 'Bridge failed to start or the workspace ID differs from the recorded project.'
    }
    $endpoint = [uri]$binding.mcpUrl
    $origin = $endpoint.GetLeftPart([System.UriPartial]::Authority)
    if ($origin -cnotmatch '^https://[a-z0-9-]+\.trycloudflare\.com$' -or $endpoint.AbsolutePath -ne '/mcp') {
        throw 'Expected the public bridge in Quick Tunnel mode.'
    }
    return $origin
}
if ($WorkerUrl -cnotmatch '^https://[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev$') {
    throw 'Expected the stable workers.dev root URL without a trailing slash.'
}
# A healthy route to this exact workspace needs no KV write or Wrangler login.
$origin = Get-TunnelOrigin
try {
    $public = Invoke-RestMethod "$WorkerUrl/health" -TimeoutSec 10
} catch {
    $public = $null
}
if ($public.workspaceId -ceq $WorkspaceId -and $public.status -eq 'ok') { return }
if ($public.workspaceId -and $public.workspaceId -cne $WorkspaceId) {
    throw "Workspace mismatch at $WorkerUrl"
}
try {
    $direct = Invoke-RestMethod "$origin/health" -TimeoutSec 15
} catch {
    # A live daemon can still advertise its previous, disconnected Quick Tunnel.
    & node $Bridge restart --tunnel -w $Project | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Could not restart this workspace bridge.' }
    $origin = Get-TunnelOrigin
    $direct = Invoke-RestMethod "$origin/health" -TimeoutSec 15
}
if ($direct.workspaceId -cne $WorkspaceId -or $direct.status -ne 'ok') {
    throw 'The current Quick Tunnel has not reached the expected workspace.'
}
& npx --yes wrangler@4 kv key put origin $origin --binding WORKSPACE --remote --config $Config
if ($LASTEXITCODE -ne 0) { throw 'Could not update the Worker KV binding.' }
