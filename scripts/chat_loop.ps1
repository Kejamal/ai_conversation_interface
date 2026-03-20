param(
    [string]$BaseUrl = "http://127.0.0.1:8000",
    [string]$SessionId = "test-session-1",
    [double]$Temperature = 0.7,
    [int]$MaxTokens = 512,
    [switch]$ShowMeta
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Net.Http

# Force UTF-8 console output to avoid garbled Chinese text.
$utf8 = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8

$chatUrl = "$($BaseUrl.TrimEnd('/'))/chat"
$messages = New-Object System.Collections.Generic.List[object]
$httpClient = New-Object System.Net.Http.HttpClient

Write-Host "连续对话测试已启动。输入 exit 可结束。" -ForegroundColor Cyan
Write-Host "BaseUrl: $BaseUrl"
Write-Host "SessionId: $SessionId"
Write-Host ""

while ($true) {
    $userInput = Read-Host "You"
    if ([string]::IsNullOrWhiteSpace($userInput)) {
        continue
    }

    if ($userInput.Trim().ToLower() -eq "exit") {
        Write-Host "会话结束。" -ForegroundColor Yellow
        break
    }

    $messages.Add([ordered]@{
        role = "user"
        content = $userInput
    })

    $body = [ordered]@{
        session_id = $SessionId
        messages = $messages
        temperature = $Temperature
        max_tokens = $MaxTokens
    }

    try {
        $jsonBody = $body | ConvertTo-Json -Depth 20
        $httpContent = [System.Net.Http.StringContent]::new(
            $jsonBody,
            [System.Text.Encoding]::UTF8,
            "application/json"
        )
        try {
            $httpResponse = $httpClient.PostAsync($chatUrl, $httpContent).GetAwaiter().GetResult()
            try {
                $respBytes = $httpResponse.Content.ReadAsByteArrayAsync().GetAwaiter().GetResult()
                $respText = [System.Text.Encoding]::UTF8.GetString($respBytes)

                if (-not $httpResponse.IsSuccessStatusCode) {
                    Write-Host "请求失败：HTTP $([int]$httpResponse.StatusCode) $respText" -ForegroundColor Red
                    continue
                }

                $response = $respText | ConvertFrom-Json
            }
            finally {
                $httpResponse.Dispose()
            }
        }
        finally {
            $httpContent.Dispose()
        }
    }
    catch {
        Write-Host "请求失败：$($_.Exception.Message)" -ForegroundColor Red
        continue
    }

    if (-not $response.reply) {
        Write-Host "响应缺少 reply 字段，请检查服务日志。" -ForegroundColor Red
        continue
    }

    $assistantReply = [string]$response.reply
    Write-Host ""
    Write-Host "Assistant: $assistantReply" -ForegroundColor Green

    if ($ShowMeta) {
        if ($null -ne $response.model) {
            Write-Host "Model: $($response.model)"
        }

        if ($null -ne $response.usage) {
            $usageJson = $response.usage | ConvertTo-Json -Compress
            Write-Host "Usage: $usageJson"
        }
    }

    Write-Host ""

    $messages.Add([ordered]@{
        role = "assistant"
        content = $assistantReply
    })
}

$httpClient.Dispose()
