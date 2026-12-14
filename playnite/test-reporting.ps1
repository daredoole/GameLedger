# Offline smoke test. A loopback receiver and fake SDK objects replace Home Assistant and Playnite.
$ErrorActionPreference = 'Stop'
$module = Import-Module (Join-Path $PSScriptRoot 'GameLedger/GameLedger.psm1') -Force -PassThru
$listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback,0)
$listener.Start()
$port = $listener.LocalEndpoint.Port
$listener.Stop()
$receiver = [Net.HttpListener]::new()
$receiver.Prefixes.Add("http://localhost:$port/")
$receiver.Start()
function Read-Report {
    param($Expected, $PreviousGameId, $Pending)
    $timer = [Diagnostics.Stopwatch]::StartNew()
    do {
        $task = if ($Pending) { $Pending } else { $receiver.GetContextAsync() }
        $Pending = $null
        $remaining = 8000 - $timer.ElapsedMilliseconds
        if ($remaining -le 0 -or -not $task.Wait([int]$remaining)) { throw "Timed out waiting for $Expected" }
        $context = $task.Result
        $reader = [IO.StreamReader]::new($context.Request.InputStream)
        try {
            $report = ConvertFrom-Json -InputObject $reader.ReadToEnd()
        } finally {
            $reader.Dispose()
            $context.Response.Close()
        }
        # Only skip heartbeats for the game that was active before this transition.
    } while ($PreviousGameId -and $report.event -eq 'playing' -and $report.game.id -eq $PreviousGameId)
    if ($report.event -ne $Expected) { throw "Expected $Expected, received $($report.event)" }
    return $report
}
try {
    $game = [PSCustomObject]@{
        Id = '11111111-2222-3333-4444-555555555555'
        Name = 'Orbital Harbor'
        Playtime = 3660
        LastActivity = [DateTime]::Parse('2025-01-10T19:00:00Z')
        Source = @{Name='Example Launcher'}
    }
    $eventArgs = @{Game=$game}
    & $module {
        param($Port, $Game)
        $script:PlayniteApi = @{Database=@{Games=(@($Game)*201)}}
        Start-LedgerWorker "http://localhost:$Port/api/webhook/test" 1
    } $port $game
    OnLibraryUpdated
    if ((Read-Report 'library').games.Count -ne 200) { throw 'First batch' }
    $last = (Read-Report 'library').games
    if ($last.Count -ne 1 -or $last[0].minutes -ne 61 -or $last[0].source -ne $game.Source.Name) {
        throw 'Last batch'
    }
    OnGameStarted $eventArgs
    if ((Read-Report 'playing').game.id -ne $game.Id) { throw 'Start' }
    if ((Read-Report 'playing').game.name -ne $game.Name) { throw 'Heartbeat' }
    # A late stop for a different title must not clear the current game.
    $other = [PSCustomObject]@{
        Id = '22222222-3333-4444-5555-666666666666'
        Name = "Caf$([char]0x00e9) Orbit"
        Playtime = 0
    }
    # Hold a real heartbeat in flight until after the game switches.
    $pendingHeartbeat = $receiver.GetContextAsync()
    if (-not $pendingHeartbeat.Wait(8000)) { throw 'Missing heartbeat before switch' }
    OnGameStarted @{Game=$other}
    $start = Read-Report 'playing' -PreviousGameId $game.Id -Pending $pendingHeartbeat
    if ($start.game.name -cne $other.Name -or $start.game.id -ne $other.Id) { throw 'Switch' }
    OnGameStopped $eventArgs
    if ((Read-Report 'playing').game.id -ne $other.Id) { throw 'Stale stop cleared current game' }
    OnGameStopped @{Game=$other}
    if ((Read-Report 'stopped' -PreviousGameId $other.Id).game.id -ne $other.Id) { throw 'Second game stop' }
    OnGameStarted $eventArgs
    if ((Read-Report 'playing').game.id -ne $game.Id) { throw 'Resume' }
    $game.Playtime += 120
    OnGameStopped $eventArgs
    if ((Read-Report 'stopped' -PreviousGameId $game.Id).game.minutes -ne 63) { throw 'Stop' }
    if ($receiver.GetContextAsync().Wait(1250)) { throw 'Heartbeat after stop' }
    Write-Output 'Passed library batches, start, heartbeat, switch, stale stop and cancellation'
} finally {
    OnApplicationStopped
    $receiver.Close()
    Remove-Module $module
}

# Exercise the menu and persisted connection with a temporary, synthetic address.
$testData = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString())
$module = Import-Module (Join-Path $PSScriptRoot 'GameLedger/GameLedger.psm1') -Force -PassThru
$receiver = [Net.HttpListener]::new()
$receiver.Prefixes.Add("http://localhost:$port/")
$receiver.Start()
try {
    $dialogs = [PSCustomObject]@{ Answer = 'invalid'; ErrorShown = $false }
    $dialogs | Add-Member ScriptMethod SelectString { return @{ Result=$true; SelectedString=$this.Answer } }
    $dialogs | Add-Member ScriptMethod ShowMessage { $this.ErrorShown = $true }
    & $module {
        param($Path, $Dialogs, $Game)
        $script:CurrentExtensionDataPath = $Path
        $script:PlayniteApi = @{Dialogs=$Dialogs; Database=@{Games=@($Game)}}
    } $testData $dialogs $game
    ConnectGameLedger
    if (-not $dialogs.ErrorShown) { throw 'Invalid address accepted' }
    $dialogs.Answer = "http://localhost:$port/api/webhook/test"
    ConnectGameLedger
    $null = Read-Report 'library'
    OnApplicationStopped
    OnApplicationStarted
    $null = Read-Report 'library'
    $dialogs.Answer = ''
    ConnectGameLedger
    if (Test-Path -LiteralPath (Join-Path $testData 'receiver.dat')) { throw 'Disconnect failed' }
    Write-Output 'Passed setup, restart and disconnect'
} finally {
    OnApplicationStopped
    $receiver.Close()
    Remove-Module $module
    if (Test-Path -LiteralPath $testData) { Remove-Item -LiteralPath $testData -Recurse -Force }
}
