# Coffe Expo Apk Builder

Aplicativo desktop para diagnosticar projetos Expo e gerar APKs localmente no Windows usando o Gradle Wrapper do próprio projeto.

## Requisitos

- Windows 10 ou posterior.
- Python 3.11 ou posterior.
- Node.js compatível com o projeto Expo.
- JDK exigido pelo Android Gradle Plugin do projeto (JDK 17 ou superior para os projetos de referência atuais).
- Android SDK Command-line Tools, plataformas e Build Tools indicados pelo diagnóstico.
- Recomendado: 25–30 GB livres em C: antes do primeiro build Android. O primeiro build baixa a distribuição Gradle, dependências e ferramentas nativas.

O aplicativo não usa EAS, não exige conta Expo nem Android Studio. O SDK, o cache Gradle gerenciado, preferências, banco de histórico e logs usam o AppData local do usuário em C:. O projeto Expo permanece no local selecionado. A pasta de APKs pode ser escolhida nas preferências.

## Instalação e execução

Abra o PowerShell nesta pasta:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m coffe_expo_apk_builder.main
```

Também é possível iniciar com `run_app.bat`. O arquivo `pyproject.toml` disponibiliza o comando `coffe-expo-apk-builder` após a instalação do projeto.

## Fluxo de build

1. Selecione a pasta que contém `package.json` e a dependência `expo`.
2. Confira o diagnóstico, caminhos e espaço livre em todos os volumes envolvidos.
3. Se necessário, selecione JDK e Android SDK. Preparação de dependências JavaScript, pacotes SDK e Expo Prebuild sempre exigem ação explícita; o Prebuild nunca usa `--clean`.
4. Escolha ARM64 ou Universal e inicie `android\gradlew.bat :app:assembleRelease`. A aplicação injeta `JAVA_HOME`, `ANDROID_HOME`, `ANDROID_SDK_ROOT` e `GRADLE_USER_HOME` apenas no processo filho. O cache Gradle do aplicativo é separado de caches compartilhados.
5. Acompanhe a saída incremental. O cancelamento encerra somente a árvore do processo iniciado pelo app.
6. Confira o APK, assinatura, identificador de pacote, versão, ABI e bundle JavaScript. Exportações escolhem um nome livre e não substituem um arquivo existente.
7. Para instalar, selecione um APK validado e um dispositivo autorizado. A instalação usa `adb install -r`; abrir o app no dispositivo é uma ação separada.

Projetos com estrutura ou módulo Android fora do padrão `:app:assembleRelease` são bloqueados quando a tarefa não pode ser confirmada com segurança. Projetos sem `android/` só recebem a pasta nativa depois da confirmação explícita do usuário.

## Demonstração e estado desta entrega

**Prévia demonstrativa** percorre os estados de processamento sem executar Gradle e sem criar um APK. Esses registros aparecem identificados como demonstração no histórico.

Nesta entrega não foram executados testes, não foram instalados JDK/Android SDK e não foi compilado APK, conforme solicitado. Para validar o Ciborgue real mais tarde, libere espaço em C:, selecione o projeto `ciborgue-app` com Expo SDK `~57.0.33`, confira JDK 17, Android SDK 36, Build Tools `36.0.0` e NDK `27.1.12297006`, e execute um build ARM64. O projeto já tem `android/`; não rode Prebuild nele.

## Logs e dados locais

Dados da aplicação ficam sob `%LOCALAPPDATA%\Coffe\Coffe Expo Apk Builder` (o caminho efetivo vem de `QStandardPaths.AppLocalDataLocation`):

- `history.sqlite3`: tentativas, parâmetros, estado e caminhos dos artefatos;
- `logs\application.jsonl`: eventos estruturados com rotação;
- `logs\<tentativa>.log`: saída incremental dos comandos;
- `gradle-cache\`: cache Gradle dedicado ao app;
- `preferences.json`: caminhos escolhidos, tema e arquitetura padrão;
- `APKs\`: destino inicial de exportação.

O relatório de diagnóstico é sanitizado, não inclui o caminho completo do projeto nem o conteúdo dos logs, e só é salvo quando solicitado.

## Limitações conhecidas

- Não há instalador Windows nesta versão.
- A validação de APK usa `apksigner` e `aapt` do Android SDK. Sem essas ferramentas, assinatura e metadados ficam não confirmados e a instalação é bloqueada.
- SDK Command-line Tools são selecionadas pelo usuário. A instalação de pacotes abre um terminal visível para que o usuário leia e aceite licenças; o aplicativo não aceita licenças automaticamente.
- A instalação do JDK é externa; o diagnóstico permite selecionar um JDK existente.
- A prévia demonstrativa não é substituta da compilação e validação reais.
