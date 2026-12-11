# Windows PowerShell 5.1. Keep the receiver address in the user's protected
# Playnite data directory, out of the module, command lines and error messages.
$script:worker = $null
$script:active = $null

function GetMainMenuItems {
    param($MenuArgs)
    $item = New-Object Playnite.SDK.Plugins.ScriptMainMenuItem
    $item.Description = 'Connect GameLedger'
    $item.FunctionName = 'ConnectGameLedger'
    $item.MenuSection = '@'
    return $item
}

function ConnectGameLedger {
    param($MenuArgs)
    $answer = $PlayniteApi.Dialogs.SelectString(
        'Paste your local GameLedger webhook. This sends your library and live game activity. Clear to disconnect.',
        'GameLedger', '')
    if (-not $answer.Result) { return }
    $address = $answer.SelectedString.Trim()
    if ($address -and $address -notmatch '^https?://(\[[0-9a-f:]+\]|[a-z0-9.-]+)(:\d{1,5})?/api/webhook/[a-z0-9_-]+$') {
        $PlayniteApi.Dialogs.ShowMessage('Enter the full Home Assistant webhook address.', 'GameLedger')
        return
    }
    try {
        $path = Join-Path $CurrentExtensionDataPath 'receiver.dat'
        if ($address) {
            $protected = ConvertTo-SecureString -String $address -AsPlainText -Force | ConvertFrom-SecureString
            [void][IO.Directory]::CreateDirectory($CurrentExtensionDataPath)
            [IO.File]::WriteAllText($path, $protected)
        } else {
            [IO.File]::Delete($path)
        }
        Stop-LedgerWorker
        if ($address) { OnApplicationStarted }
    } catch {
        $PlayniteApi.Dialogs.ShowMessage('Could not save the GameLedger connection.', 'GameLedger')
    }
}

function ConvertTo-LedgerGame {
    param($Game)
    $record = @{
        id = [string]$Game.Id
        name = [string]$Game.Name
        minutes = [long][Math]::Floor($Game.Playtime / 60.0)
    }
    if ($Game.Source.Name) { $record.source = $Game.Source.Name }
    if ($Game.LastActivity) {
        $record.last_played = ([DateTimeOffset]$Game.LastActivity).ToUnixTimeSeconds()
    }
    return $record
}

# A single background runspace preserves ordering and keeps HTTP off the UI thread.
# Only plain game records enter this queue, never live Playnite objects.
function Start-LedgerWorker {
    param([string]$Address, [int]$Heartbeat = 180)
    $script:queue = New-Object 'System.Collections.Concurrent.BlockingCollection[object]'
    $script:worker = [PowerShell]::Create()
    [void]$script:worker.AddScript({
        param($Queue, $Address, $Heartbeat)
        $ErrorActionPreference = 'Stop'
        Add-Type -AssemblyName System.Net.Http
        $handler = New-Object System.Net.Http.HttpClientHandler
        $handler.AllowAutoRedirect = $false
        $client = [System.Net.Http.HttpClient]::new($handler)
        $client.Timeout = [TimeSpan]::FromSeconds(5)
        $live = $null
        try {
            while (-not $Queue.IsCompleted) {
                $message = $null
                if ($Queue.TryTake([ref]$message, $Heartbeat * 1000)) {
                    if ($message.event -eq 'playing') { $live = $message }
                    if ($message.event -eq 'stopped') { $live = $null }
                } elseif ($Queue.IsCompleted -or -not $live) {
                    continue
                } else {
                    $message = $live
                }
                $body = [System.Net.Http.StringContent]::new(
                    (ConvertTo-Json -InputObject $message -Compress -Depth 5), [Text.Encoding]::UTF8, 'application/json')
                try {
                    $response = $client.PostAsync($Address, $body).GetAwaiter().GetResult()
                    $response.Dispose()
                } catch {
                    # HA may be restarting. Do not surface an exception containing the private URL.
                } finally { $body.Dispose() }
            }
        } finally { $client.Dispose() }
    }).AddArgument($script:queue).AddArgument($Address).AddArgument($Heartbeat)
    $script:job = $script:worker.BeginInvoke()
}

function Stop-LedgerWorker {
    if (-not $script:worker) { return }
    $script:queue.CompleteAdding()
    if (-not $script:job.AsyncWaitHandle.WaitOne(1500)) { $script:worker.Stop() }
    $script:worker.Dispose()
    $script:queue.Dispose()
    $script:worker = $null
}

function OnApplicationStarted {
    $path = Join-Path $CurrentExtensionDataPath 'receiver.dat'
    if (-not [IO.File]::Exists($path) -or $script:worker) { return }
    try {
        $secure = ConvertTo-SecureString -String ([IO.File]::ReadAllText($path)) -ErrorAction Stop
        $address = [System.Net.NetworkCredential]::new('', $secure).Password
        Start-LedgerWorker $address
        OnLibraryUpdated
        if ($script:active) { $script:queue.Add(@{ event='playing'; game=$script:active }) }
    } catch {
        $PlayniteApi.Dialogs.ShowMessage('Reconnect GameLedger from the Extensions menu.', 'GameLedger')
    }
}

function OnLibraryUpdated {
    if (-not $script:worker) { return }
    $games = New-Object 'System.Collections.Generic.List[object]'
    foreach ($game in $PlayniteApi.Database.Games) {
        if ([string]::IsNullOrWhiteSpace($game.Name)) { continue }
        $games.Add((ConvertTo-LedgerGame $game))
        if ($games.Count -eq 200) {
            $script:queue.Add(@{ event='library'; games=$games.ToArray() })
            $games.Clear()
        }
    }
    if ($games.Count) { $script:queue.Add(@{ event='library'; games=$games.ToArray() }) }
}

function OnGameStarted {
    param($EventArgs)
    $script:active = ConvertTo-LedgerGame $EventArgs.Game
    if ($script:worker) { $script:queue.Add(@{ event='playing'; game=$script:active }) }
}

function OnGameStopped {
    param($EventArgs)
    if ($script:active.id -ne [string]$EventArgs.Game.Id) { return }
    $script:active = $null
    if ($script:worker) {
        $script:queue.Add(@{ event='stopped'; game=(ConvertTo-LedgerGame $EventArgs.Game) })
    }
}

function OnApplicationStopped {
    Stop-LedgerWorker
}

Export-ModuleMember -Function GetMainMenuItems, ConnectGameLedger, OnApplicationStarted, OnApplicationStopped, OnGameStarted, OnGameStopped, OnLibraryUpdated
