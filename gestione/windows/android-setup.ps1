# Idempotent install of command-line Android tools; no Angular/Gradle build here.
$ErrorActionPreference = 'Stop'
$Root=(Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Data=if($env:MTG_DATA_DIR){[IO.Path]::GetFullPath($env:MTG_DATA_DIR)}else{Join-Path $env:LOCALAPPDATA 'MTGDeckStudio'}
function Run-Checked($Executable,[string[]]$Arguments){
    & $Executable @Arguments
    if($LASTEXITCODE -ne 0){throw "Comando non riuscito ($LASTEXITCODE): $Executable"}
}
function Java21($JdkPath){
    if(!$JdkPath){return $false}
    $file=Join-Path $JdkPath 'release'
    return ((Test-Path (Join-Path $JdkPath 'bin\keytool.exe')) -and (Test-Path $file) -and ((Get-Content $file -Raw) -match 'JAVA_VERSION="21(\.|")'))
}
function Find-Java21 {
    $choices=@($env:JAVA_HOME,(Join-Path $env:ProgramFiles 'Android\Android Studio\jbr'))
    $choices+=@(Get-ChildItem (Join-Path $env:ProgramFiles 'Microsoft') -Directory -Filter 'jdk-21*' -ErrorAction SilentlyContinue | Sort-Object Name -Descending | ForEach-Object FullName)
    foreach($j in $choices){if(Java21 $j){return $j}}
}
function Find-Npm {
    $cmd=Get-Command npm.cmd -ErrorAction SilentlyContinue
    if($cmd){return $cmd.Source}
    $file=Join-Path $env:ProgramFiles 'nodejs\npm.cmd'
    if(Test-Path $file){return $file}
}
try {
    Set-Location $Root
    Write-Host 'Setup Android MTG Deck Studio: installa JDK 21, Node/npm se mancanti e SDK Android 35.'
    Write-Host 'I download possono richiedere diversi GB. Non viene creata alcuna build nel checkout.'
    Write-Host 'Licenza Android SDK: https://developer.android.com/studio/terms'
    if((Read-Host 'Accetti le licenze dei componenti da installare e vuoi continuare? [S/N]') -notmatch '^[sS]$'){throw 'Installazione annullata.'}
    $java=Find-Java21
    if(!$java){
        $winget=(Get-Command winget.exe -ErrorAction Stop).Source
        Run-Checked $winget @('install','--id','Microsoft.OpenJDK.21','--exact','--source','winget','--accept-package-agreements','--accept-source-agreements')
        $java=Find-Java21
    }
    if(!$java){throw 'JDK 21 non trovato dopo installazione.'}
    $npm=Find-Npm
    if(!$npm){
        $winget=(Get-Command winget.exe -ErrorAction Stop).Source
        Run-Checked $winget @('install','--id','OpenJS.NodeJS.LTS','--exact','--source','winget','--accept-package-agreements','--accept-source-agreements')
        $npm=Find-Npm
    }
    if(!$npm){throw 'npm non trovato dopo installazione.'}
    $sdk=if($env:ANDROID_HOME){$env:ANDROID_HOME}elseif($env:ANDROID_SDK_ROOT){$env:ANDROID_SDK_ROOT}else{Join-Path $env:LOCALAPPDATA 'Android\Sdk'}
    $sdk=[IO.Path]::GetFullPath($sdk)
    $env:JAVA_HOME=$java; $env:ANDROID_HOME=$sdk; $env:ANDROID_SDK_ROOT=$sdk
    $env:Path=(Join-Path $java 'bin')+';'+(Split-Path $npm)+';'+$env:Path
    $node=(Get-Command node.exe -ErrorAction Stop).Source
    & $node -e "if(Number(process.versions.node.split('.')[0])<20) process.exit(1)"
    if($LASTEXITCODE -ne 0){throw 'Node.js 20+ richiesto; aggiorna Node.js.'}
    $sdkmanager=Join-Path $sdk 'cmdline-tools\latest\bin\sdkmanager.bat'
    if(!(Test-Path $sdkmanager)){
        $archive='commandlinetools-win-15859902_latest.zip'
        $sha='90ae805d20434428bffcb699c290860f19bb5f66a67e6b330067e3de801fb04a'
        $work=Join-Path ([IO.Path]::GetTempPath()) ('mtg-sdk-'+[Guid]::NewGuid().ToString())
        New-Item -ItemType Directory -Path $work | Out-Null
        try {
            $zip=Join-Path $work $archive
            Invoke-WebRequest -UseBasicParsing -Uri "https://dl.google.com/android/repository/$archive" -OutFile $zip
            if((Get-FileHash $zip -Algorithm SHA256).Hash.ToLowerInvariant() -ne $sha){throw 'Checksum Android SDK non corrispondente.'}
            Expand-Archive -Path $zip -DestinationPath $work
            $parent=Join-Path $sdk 'cmdline-tools'
            New-Item -ItemType Directory -Path $parent -Force | Out-Null
            $dest=Join-Path $parent 'latest'
            if(Test-Path $dest){throw 'La cartella cmdline-tools/latest esiste ma non contiene sdkmanager. Riparala o rinominala prima di riprovare.'}
            Move-Item (Join-Path $work 'cmdline-tools') $dest
        }finally{Remove-Item $work -Recurse -Force}
    }
    # User explicitly agreed above; sdkmanager requires confirmation per license.
    1..100 | ForEach-Object {'y'} | & $sdkmanager "--sdk_root=$sdk" --licenses
    if($LASTEXITCODE -ne 0){throw 'Accettazione licenze SDK non riuscita.'}
    Run-Checked $sdkmanager @("--sdk_root=$sdk",'platforms;android-35','build-tools;35.0.0','platform-tools')
    New-Item -ItemType Directory -Path $Data -Force | Out-Null
    $config=Join-Path $Data 'android-toolchain.json'
    $tmp=$config+'.tmp'
    $settings=@{java=$java;sdk=$sdk;npm=$npm}|ConvertTo-Json
    [IO.File]::WriteAllText($tmp,$settings,[Text.UTF8Encoding]::new($false))
    Move-Item $tmp $config -Force
    $py=Join-Path $Data 'server-venv\Scripts\python.exe'
    if(Test-Path $py){Run-Checked $py @('-m','gestione.android_release','--data-dir',$Data,'--enable')}
    elseif(Get-Command py.exe -ErrorAction SilentlyContinue){Run-Checked 'py.exe' @('-3','-m','gestione.android_release','--data-dir',$Data,'--enable')}
    else{Run-Checked 'python.exe' @('-m','gestione.android_release','--data-dir',$Data,'--enable')}
    Write-Host "Configurazione Android completata. Configurazione privata: $config" -ForegroundColor Green
    Write-Host 'Il supervisore generera l APK in background dopo health positivo. Riavvia il daemon una volta se gira ancora con la versione precedente.'
    exit 0
}catch{Write-Host $_.Exception.Message -ForegroundColor Red;exit 1}
