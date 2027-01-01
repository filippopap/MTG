param([ValidateSet("Install","Start","Stop","Status","Remote","Profile","Maintenance","Uninstall","Choose","EDHPower")][string]$Action="Install", [ValidateSet("","server-lite","server-performance")][string]$RequestedProfile="")
$ErrorActionPreference="Stop"
$Root=(Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Data=if($env:MTG_DATA_DIR){[IO.Path]::GetFullPath($env:MTG_DATA_DIR)}else{Join-Path $env:LOCALAPPDATA "MTGDeckStudio"}
$Venv=Join-Path $Data "server-venv"
$Python=Join-Path $Venv "Scripts\python.exe"
$HostScript=Join-Path $Root "server_host.py"
$identity=[Security.Principal.WindowsIdentity]::GetCurrent()
$User=$identity.Name
$Suffix=$identity.User.Value
$Task="MTGDeckStudio-Server-$Suffix"
$Maintenance="MTGDeckStudio-Maintenance-$Suffix"
function Invoke-Python([string[]]$Arguments){
    & $Python $HostScript --data-dir $Data @Arguments
    if($LASTEXITCODE -ne 0){throw "Comando Python non riuscito ($LASTEXITCODE)."}
}
function Get-Config { (Invoke-Python @("show") | Out-String) | ConvertFrom-Json }
function Require-Install {
    if(!(Test-Path $Python)){throw "Avvia prima InstallaServerWindows.bat."}
}
function Has-Task($Name){ [bool](Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue) }
function Stop-Server { if(Has-Task $Task){Stop-ScheduledTask -TaskName $Task; Start-Sleep -Seconds 2} }
function Start-Server {
    if(!(Has-Task $Task)){throw "Attivita non registrata. Esegui InstallaServerWindows.bat."}
    Start-ScheduledTask -TaskName $Task
    $cfg=Get-Config
    for($i=0;$i -lt 25;$i++){
        Start-Sleep -Seconds 1
        try{
            $health=Invoke-RestMethod -Uri "http://127.0.0.1:$($cfg.port)/healthz" -TimeoutSec 2
            $session=Invoke-RestMethod -Uri "http://127.0.0.1:$($cfg.port)/api/session" -TimeoutSec 2
            if($health.status -eq "ok" -and $session.profile -eq $cfg.profile -and !$session.guests -and !$session.registration -and (Get-ScheduledTask -TaskName $Task).State -eq "Running"){Write-Host "Server disponibile: $($cfg.url)" -ForegroundColor Green;return}
        }catch{}
    }
    if((Get-ScheduledTask -TaskName $Task).State -eq "Running"){
        Write-Warning "Supervisore in esecuzione; possibile verifica iniziale ancora in corso. Controlla StatoServerWindows.bat e $Data\server-logs\auto-restart.log."
        return
    }
    throw "Server non raggiungibile. Controlla $Data\server-logs\server.log e Utilita di pianificazione."
}
function Select-Profile {
    $old=Get-Config
    Write-Host "1. Server Lite (PC datati, poca RAM)"
    Write-Host "2. Server Performance (PC piu potente)"
    $selection=if($RequestedProfile -eq "server-lite"){"1"}elseif($RequestedProfile -eq "server-performance"){"2"}else{Read-Host "Profilo [Invio = $($old.profile)]"}
    $profile=switch($selection){"1"{"server-lite"};"2"{"server-performance"};""{$old.profile};default{throw "Scelta non valida."}}
    $port=Read-Host "Porta locale [Invio = $($old.port)]"
    if(!$port){$port=[string]$old.port}
    if($old.remote_host -and ([string]$port -ne [string]$old.port)){throw "Con accesso remoto gia configurato conserva la porta o riconfigura Tailscale manualmente."}
    Invoke-Python @("configure","--profile",$profile,"--port",$port)
}
function Register-Tasks {
    # Never install as SYSTEM or request elevated execution of user-writable code.
    $runMode=Read-Host "Avvio: 1 = al login, 2 = anche prima del login (password Windows). [1]"
    if($runMode -notin @("","1","2")){throw "Scelta non valida."}
    $boot=($runMode -eq "2")
    $argument='"{0}" --data-dir "{1}" run --log' -f $HostScript,$Data
    $maintArgument='"{0}" --data-dir "{1}" maintenance --log' -f $HostScript,$Data
    $serverAction=New-ScheduledTaskAction -Execute $Python -Argument $argument -WorkingDirectory $Root
    $maintAction=New-ScheduledTaskAction -Execute $Python -Argument $maintArgument -WorkingDirectory $Root
    $trigger=if($boot){New-ScheduledTaskTrigger -AtStartup}else{New-ScheduledTaskTrigger -AtLogOn -User $User}
    $daily=New-ScheduledTaskTrigger -Daily -At "03:00"
    $settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
    $maintSettings=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 2) -MultipleInstances IgnoreNew
    if($boot){
        Write-Host "Usa la password reale dell'account Windows corrente, non PIN/Windows Hello. Non viene salvata dall'app."
        $secret=Read-Host "Password Windows per $User" -AsSecureString
        $cred=[System.Management.Automation.PSCredential]::new($User,$secret)
        $password=$cred.GetNetworkCredential().Password
        try{
            $a=New-ScheduledTask -Action $serverAction -Trigger $trigger -Settings $settings -Principal (New-ScheduledTaskPrincipal -UserId $User -LogonType Password -RunLevel Limited)
            $b=New-ScheduledTask -Action $maintAction -Trigger $daily -Settings $maintSettings -Principal (New-ScheduledTaskPrincipal -UserId $User -LogonType Password -RunLevel Limited)
            Register-ScheduledTask -TaskName $Task -InputObject $a -User $User -Password $password -Force | Out-Null
            Register-ScheduledTask -TaskName $Maintenance -InputObject $b -User $User -Password $password -Force | Out-Null
        }finally{$password=$null;$cred=$null;$secret.Dispose()}
    }else{
        $principal=New-ScheduledTaskPrincipal -UserId $User -LogonType Interactive -RunLevel Limited
        Register-ScheduledTask -TaskName $Task -Action $serverAction -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
        Register-ScheduledTask -TaskName $Maintenance -Action $maintAction -Trigger $daily -Settings $maintSettings -Principal $principal -Force | Out-Null
    }
}
if($Action -eq "Choose"){
    $existing=Get-ScheduledTask -TaskName $Task -ErrorAction SilentlyContinue
    if($existing -and (Test-Path $Python) -and $existing.Actions[0].Arguments.Contains('"' + $HostScript + '"')){$Action="Profile"}else{$Action="Install"}
}
switch($Action){
    "Install" {
        if(!(Test-Path (Join-Path $Root ".git"))){throw "Serve un checkout Git: il supervisore compila la release verificata."}
        New-Item -ItemType Directory -Force -Path $Data | Out-Null
        Stop-Server
        if(!(Test-Path $Python)){
            if(Get-Command py.exe -ErrorAction SilentlyContinue){& py.exe -3 -m venv $Venv}
            elseif(Get-Command python.exe -ErrorAction SilentlyContinue){& python.exe -m venv $Venv}
            else{throw "Installa Python 3.10+ (https://www.python.org/downloads/windows/) e riprova."}
            if($LASTEXITCODE -ne 0){throw "Creazione ambiente Python non riuscita."}
        }
        & $Python -c "import sys, tkinter; assert sys.version_info >= (3,10)"
        if($LASTEXITCODE -ne 0){throw "Serve Python 3.10+ con Tkinter."}
        & $Python -m pip install --disable-pip-version-check --only-binary=:all: -r (Join-Path $Root "requirements.txt") -r (Join-Path $Root "requirements-web.txt")
        if($LASTEXITCODE -ne 0){throw "Installazione dipendenze non riuscita."}
        if(Test-Path (Join-Path $Data "studio.sqlite3")){Invoke-Python @("maintenance")}
        Select-Profile
        Invoke-Python @("init")
        Register-Tasks
        Start-Server
        Write-Host "Per accesso remoto: ConfiguraAccessoRemotoWindows.bat"
    }
    "Start" {Require-Install; Start-Server}
    "Stop" {Stop-Server; Write-Host "Server arrestato. I dati sono conservati."}
    "Status" {Require-Install; Get-Config | Format-List; Get-ScheduledTask -TaskName $Task,$Maintenance -ErrorAction SilentlyContinue | Select-Object TaskName,State; Write-Host "Log: $Data\server-logs"}
    "Profile" {Require-Install; Select-Profile; Stop-Server; Start-Server}
    "Maintenance" {Require-Install; Invoke-Python @("maintenance")}
    "Remote" {
        Require-Install
        $ts=Get-Command tailscale.exe -ErrorAction SilentlyContinue
        if($ts){$exe=$ts.Source}else{$exe=Join-Path $env:ProgramFiles "Tailscale\tailscale.exe"}
        if(!(Test-Path $exe)){throw "Installa Tailscale da https://tailscale.com/download/windows, accedi e riprova."}
        $raw=& $exe status --json
        if($LASTEXITCODE -ne 0){throw "Tailscale non connesso."}
        $status=($raw | Out-String) | ConvertFrom-Json
        if($status.BackendState -ne "Running"){throw "Accedi prima a Tailscale."}
        $dns=([string]$status.Self.DNSName).TrimEnd(".")
        if($dns -notmatch '^[a-zA-Z0-9][a-zA-Z0-9.-]*\.ts\.net$'){throw "MagicDNS non disponibile."}
        $raw=& $exe serve status --json
        if($LASTEXITCODE -ne 0){throw "Impossibile verificare lo stato Serve."}
        $serve=($raw | Out-String) | ConvertFrom-Json
        if($null -eq $serve){throw "Stato Serve non verificabile."}
        if($serve.AllowFunnel -and ($serve.AllowFunnel.PSObject.Properties | Where-Object {$_.Value -eq $true})){throw "Funnel pubblico gia configurato. Non procedo."}
        $cfg=Get-Config
        if($serve.Web){
            foreach($web in $serve.Web.PSObject.Properties){
                if($web.Name -ne "${dns}:443"){throw "Altri servizi Serve configurati: configura manualmente."}
                foreach($handler in $web.Value.Handlers.PSObject.Properties){
                    if($handler.Name -ne "/" -or $handler.Value.Proxy -notin @("http://127.0.0.1:$($cfg.port)","http://localhost:$($cfg.port)")){throw "Serve ha gia un servizio diverso: non lo sovrascrivo."}
                }
            }
        }
        Write-Host "Attivo HTTPS privato su https://$dns. Nessuna apertura porte router."
        if((Read-Host "Confermi? [s/N]") -ne "s"){return}
        # Start and verify the actual private app before exposing it in the tailnet.
        Invoke-Python @("configure","--remote-host",$dns)
        Stop-Server; Start-Server
        & $exe serve --bg "http://127.0.0.1:$($cfg.port)"
        if($LASTEXITCODE -ne 0){throw "Tailscale Serve non riuscito. Correggi Tailscale e ripeti la configurazione."}
        Write-Host "Per l'accesso anche dopo logout: icona Tailscale > Preferences > Run unattended."
    }
    "EDHPower" {
        Require-Install
        & $Python -m pip install --only-binary=:all: "playwright>=1.50,<2"
        if($LASTEXITCODE -ne 0){throw "Installazione Playwright non riuscita."}
        & $Python -m playwright install chromium
        if($LASTEXITCODE -ne 0){throw "Installazione Chromium non riuscita."}
        Write-Host "Componente opzionale installato nell'ambiente del server. Riavvia il server."
    }
    "Uninstall" {
        if((Read-Host "Rimuovere le attivita pianificate (dati conservati)? [s/N]") -ne "s"){return}
        Stop-Server
        foreach($n in @($Task,$Maintenance)){if(Has-Task $n){Unregister-ScheduledTask -TaskName $n -Confirm:$false}}
        Write-Host "Dati e ambiente Python conservati in $Data. Se usavi Serve, disattivalo dal client Tailscale senza modificare altri servizi."
    }
}
