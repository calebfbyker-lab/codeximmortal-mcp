<#
A2A fixture acceptance checks (UNCERTIFIED, test-only).
Requires a running local-training/a2a_fixture.py and curl.exe.
Prompts for the A2A fixture token (not the console token). The token is
written only to a temporary header file that is deleted on exit and is never
printed. Do not paste tokens into chat, issues or source control.
#>
param([string]$Base = "http://127.0.0.1:8767")

$ErrorActionPreference = "Stop"
$script:failures = 0
$tmp = Join-Path $env:TEMP ("a2a-test-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $tmp | Out-Null

function Check($name, [bool]$ok) {
    if ($ok) { Write-Host ("PASS  " + $name) }
    else { Write-Host ("FAIL  " + $name); $script:failures++ }
}

function Write-Headers($path, $token, $version) {
    @("Authorization: Bearer $token", "A2A-Version: $version", "Content-Type: application/json") |
        Set-Content -Path $path -Encoding ascii
}

function Invoke-A2A($File, $HeaderFile) {
    $raw = @(curl.exe -s -S --max-time 10 -w "`n%{http_code}" -H "@$HeaderFile" --data-binary "@$File" "$Base/a2a")
    $code = [int]$raw[-1]
    $body = if ($raw.Count -gt 1) { ($raw[0..($raw.Count - 2)] -join "`n") } else { "" }
    $parsed = $null
    try { $parsed = $body | ConvertFrom-Json } catch { }
    [pscustomobject]@{ Status = $code; Body = $body; Json = $parsed }
}

function New-Json($obj, $name) {
    $path = Join-Path $tmp $name
    $obj | ConvertTo-Json -Depth 10 -Compress | Set-Content -Path $path -Encoding ascii
    $path
}

function New-SendMessage($mid, $objective, $operation) {
    @{
        jsonrpc = "2.0"; id = "send-1"; method = "SendMessage"
        params = @{
            message = @{
                messageId = $mid; role = "ROLE_USER"
                parts = @(@{ mediaType = "application/json"; data = @{
                    operation = $operation; objective = $objective
                    contextBundleId = "fixture.console.v1" } })
            }
            configuration = @{ returnImmediately = $true }
        }
    }
}

try {
    $sec = Read-Host "A2A fixture token (NOT the console token)" -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    $tok = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)

    $good = Join-Path $tmp "good.txt"
    $wrong = Join-Path $tmp "wrong.txt"
    $old = Join-Path $tmp "old.txt"
    Write-Headers $good $tok "1.0"
    Write-Headers $wrong "wrong" "1.0"
    Write-Headers $old $tok "0.3"
    $tok = $null

    $cardRaw = curl.exe -s -S --max-time 10 "$Base/.well-known/agent-card.json"
    $card = $cardRaw | ConvertFrom-Json
    Check "Agent Card advertises JSONRPC 1.0" (
        $card.supportedInterfaces[0].protocolBinding -eq "JSONRPC" -and
        $card.supportedInterfaces[0].protocolVersion -eq "1.0")
    Check "Agent Card declares no streaming" ($card.capabilities.streaming -eq $false)

    $mid = [guid]::NewGuid().ToString()
    $sendFile = New-Json (New-SendMessage $mid "curl acceptance test" "fixture.review") "send.json"

    Check "Wrong token is rejected with 401" ((Invoke-A2A $sendFile $wrong).Status -eq 401)
    Check "Wrong A2A-Version is rejected with 400" ((Invoke-A2A $sendFile $old).Status -eq 400)

    $r1 = Invoke-A2A $sendFile $good
    Check "SendMessage returns HTTP 200" ($r1.Status -eq 200)
    $taskId = $null
    if ($r1.Json -and $r1.Json.result -and $r1.Json.result.task) { $taskId = $r1.Json.result.task.id }
    Check "SendMessage returns a task id" ([bool]$taskId)
    if (-not $taskId) {
        Write-Host "Stopping: no task id. Server response (no tokens):"
        Write-Host $r1.Body
        throw "SendMessage did not return a task."
    }

    $r2 = Invoke-A2A $sendFile $good
    Check "Resending the same message returns the same task" ($r2.Json.result.task.id -eq $taskId)

    $changed = New-Json (New-SendMessage $mid "changed objective" "fixture.review") "changed.json"
    $r3 = Invoke-A2A $changed $good
    Check "Reusing a message ID with different content is rejected" ($null -ne $r3.Json.error)

    $getFile = New-Json @{ jsonrpc = "2.0"; id = "get-1"; method = "GetTask"; params = @{ id = $taskId } } "get.json"
    $task = $null
    foreach ($i in 1..20) {
        Start-Sleep -Milliseconds 500
        $g = Invoke-A2A $getFile $good
        if ($g.Json.result.status.state -match "COMPLETED|FAILED|REJECTED|CANCELED") { $task = $g.Json.result; break }
    }
    Check "Task reaches TASK_STATE_COMPLETED" ($task -and $task.status.state -eq "TASK_STATE_COMPLETED")
    if ($task -and $task.artifacts) {
        $data = $task.artifacts[0].parts[0].data
        Check "Artifact is synthetic with zero model calls and children" (
            $data.synthetic -eq $true -and $data.modelCalls -eq 0 -and $data.children -eq 0)
        Check "Artifact reports no applied changes and no training" (
            $data.applied -eq $false -and $data.trainingPerformed -eq $false)
    }
    else {
        Check "Artifact is present" $false
    }

    $cancel = New-Json @{ jsonrpc = "2.0"; id = "c-1"; method = "CancelTask"; params = @{ id = $taskId } } "cancel.json"
    Check "Unimplemented CancelTask returns -32601" ((Invoke-A2A $cancel $good).Json.error.code -eq -32601)

    $shell = New-Json (New-SendMessage ([guid]::NewGuid().ToString()) "x" "shell.run") "shell.json"
    Check "Unapproved route is rejected" ($null -ne (Invoke-A2A $shell $good).Json.error)
}
finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}

if ($script:failures -gt 0) {
    Write-Host ("{0} check(s) failed. Status remains UNCERTIFIED." -f $script:failures)
    exit 1
}
Write-Host "All checks passed. This is acceptance evidence for this fixture only; status remains UNCERTIFIED."
exit 0
