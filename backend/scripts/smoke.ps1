# Equivalente em PowerShell de scripts/smoke.sh (Windows sem Git Bash).
# Requer PowerShell 7 (pwsh): usa -SkipHttpErrorCheck.
$ErrorActionPreference = 'Stop'
$api = if ($env:API) { $env:API } else { 'http://localhost:8000' }
$sample = '02_nf_ok_acima_limite.pdf'

function Request($method, $path, $headers = @{}, $body = $null) {
    $params = @{
        Method = $method
        Uri = "$api$path"
        Headers = $headers
        SkipHttpErrorCheck = $true
    }
    if ($body) { $params.Body = $body; $params.ContentType = 'application/json' }
    return Invoke-WebRequest @params
}

Write-Host '1) reset'
Request POST '/api/dev/reset' | Out-Null

Write-Host '2) enviar exemplo 02'
$r = Request POST "/api/samples/$sample/submit"
$id = ($r.Content | ConvertFrom-Json).id
Write-Host "   invoice_id=$id"

function Wait-Status($wanted) {
    for ($i = 0; $i -lt 60; $i++) {
        $cur = (Request GET "/api/invoices/$id").Content | ConvertFrom-Json
        if ($cur.status -eq $wanted) { return }
        Start-Sleep -Milliseconds 500
    }
    throw "TIMEOUT esperando $wanted"
}

Write-Host '3) esperar WAITING_APPROVAL'
Wait-Status 'WAITING_APPROVAL'

Write-Host '4) decisão como operadora deve dar 403'
$r = Request POST "/api/admin/invoices/$id/decision" @{ 'X-User-Role' = 'operator' } '{"action":"approve"}'
if ($r.StatusCode -ne 403) { throw "esperado 403, veio $($r.StatusCode)" }

Write-Host '5) aprovar como gestor'
$r = Request POST "/api/admin/invoices/$id/decision" @{ 'X-User-Name' = 'Bruno'; 'X-User-Role' = 'manager' } '{"action":"approve","comment":"Aprovado no smoke test"}'
if ($r.StatusCode -ne 200) { throw "falha ao aprovar: $($r.Content)" }

Write-Host '6) esperar SCHEDULED'
Wait-Status 'SCHEDULED'

Write-Host '7) reenviar o mesmo PDF deve dar 409'
$r = Request POST "/api/samples/$sample/submit"
if ($r.StatusCode -ne 409) { throw "esperado 409, veio $($r.StatusCode)" }

Write-Host '8) arquivo que não é PDF deve dar 400'
$r = Invoke-WebRequest -Method POST -Uri "$api/api/invoices" -Form @{ file = Get-Item '../AGENTS.md' } -SkipHttpErrorCheck -UseBasicParsing
if ($r.StatusCode -ne 400) { throw "esperado 400, veio $($r.StatusCode)" }

Write-Host 'SMOKE OK'
