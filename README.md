# Coffee Expo Apk Builder

**Versão 1.0.1** · Desenvolvido por **Café - Sistemas & Softwares**

Aplicativo desktop gratuito para **Windows** que diagnostica projetos Expo/React Native e gera **APKs Android reais localmente** usando o Gradle Wrapper do próprio projeto — sem depender do EAS Build na nuvem, sem filas, sem Android Studio e sem alterar variáveis de ambiente globais do sistema.

---

## Para que serve

Compilar um projeto Expo localmente no Windows costuma exigir configuração manual de JDK 17, Android SDK, `sdkmanager`, pacotes exatos de plataforma/Build Tools, ajustes de memória do Gradle/C++ e contornos para o limite de 260 caracteres (`MAX_PATH`) no CMake/Ninja.

O **Coffee Expo Apk Builder** centraliza esse fluxo em uma interface desktop direta e segura:

- **Provisionamento guiado e isolado:** baixa e auto-seleciona Eclipse Temurin JDK 17, Android SDK Command-Line Tools, `platform-tools`, `platforms` e `build-tools` exigidos pelo projeto dentro de `%LOCALAPPDATA%\CoffeApkBuilder\toolchains`.
- **Proteção contra falhas comuns no Windows:**
  - Cache Gradle curto gerenciado por padrão em `C:\cg` (com fallback automático para `%LOCALAPPDATA%\cg` caso falte permissão de escrita) + checagem de `LongPathsEnabled` no Windows e aviso preventivo na aba **Ambiente** para evitar estouro de 260 caracteres (`MAX_PATH`) no CMake/Ninja do React Native 0.86+.
  - Detecção inteligente de `Filename longer than 260 characters` na tela de falha com botão direto **Mudar cache Gradle para `C:\cg` e tentar novamente**.
  - Controle de paralelismo por memória (`--max-workers` e `CMAKE_BUILD_PARALLEL_LEVEL`) para evitar quedas por falta de RAM ou arquivo de paginação em máquinas com 8–16 GB.
  - Invocação segura de scripts `.bat`/`.cmd` com suporte a espaços no caminho e UTF-8.
- **Execução real e rastreável:** roda `android\gradlew.bat :app:assembleRelease` com acompanhamento incremental das etapas, cancelamento limpo da árvore de processos e logs estruturados sanitizados.
- **Validação e instalação:** verifica assinatura (`apksigner`), metadados/ABIs (`aapt`), presença do bundle JavaScript, exporta o APK com nome livre de conflitos e permite instalar via `adb install -r` em aparelhos autorizados.
- **Atualizações verificadas via GitHub Releases:** consulta releases oficiais por HTTPS e valida o instalador obrigatoriamente contra `SHA256SUMS.txt` antes de executar.

---

## Público-alvo

O aplicativo foi projetado para:

- **Desenvolvedores Expo e React Native no Windows** que precisam gerar APKs de teste, homologação ou entrega rápida sem depender de limites gratuitos do EAS Build ou acesso à nuvem.
- **Equipes enxutas e freelancers** que mantêm múltiplos aplicativos Expo e querem diagnosticar rapidamente JDK, SDK, NDK, espaço em disco e assinaturas antes de compilar.
- **Estudantes, makers e criadores** (incluindo projetos com hardware/Bluetooth/IoT) que operam em notebooks Windows comuns e precisam de configuração guiada sem complicar o sistema operacional.

---

## Capturas de tela

### Visão geral (Tema Escuro e Tema Claro)

| Tema Escuro | Tema Claro |
|---|---|
| ![Visão geral no tema escuro](docs/screenshots/overview-dark.png) | ![Visão geral no tema claro](docs/screenshots/overview-light.png) |

### Provisionamento guiado e Diagnóstico do ambiente

| Configurar ferramentas de compilação | Diagnóstico do ambiente |
|---|---|
| ![Provisionamento guiado de JDK e Android SDK](docs/screenshots/toolchain-setup-dark.png) | ![Diagnóstico de requisitos do ambiente](docs/screenshots/environment-dark.png) |

### APK validado e Atualizações em Configurações

| Conclusão do build e validação do APK | Configurações e Auto-Update SHA-256 |
|---|---|
| ![APK gerado e validado com sucesso](docs/screenshots/build-success-dark.png) | ![Preferências e atualizações do aplicativo](docs/screenshots/settings-update-dark.png) |

---

## Requisitos do sistema

- **Sistema operacional:** Windows 10 ou Windows 11 (64 bits).
- **Python:** 3.11 ou posterior (quando executado a partir do código-fonte).
- **Node.js:** compatível com o projeto Expo alvo (no `PATH`).
- **Armazenamento:** recomendado 25–30 GB livres no volume usado para JDK, Android SDK, NDK, CMake e cache Gradle no primeiro build.
- **Projeto Expo:** pasta contendo `package.json` com a dependência `expo`. Projetos sem `android/` podem executar o Expo Prebuild sob confirmação explícita dentro da aba **Ambiente**.

---

## Instalação e execução

### A partir do código-fonte

```powershell
git clone https://github.com/sAlly-19/Coffee-Expo-Apk-Builder.git
cd Coffee-Expo-Apk-Builder
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:PYTHONPATH = "src"
python -m coffe_expo_apk_builder.main
```

Você também pode iniciar com `run_app.bat` na raiz do repositório ou instalar em modo editável (`pip install -e .`) e executar `coffe-expo-apk-builder`.

### Gerando o instalador Windows personalizado (opcional)

Os arquivos de empacotamento ficam em [packaging/](packaging/):

- `packaging/generate_installer_assets.py` — gera o ícone `coffee-icon.ico` e os banners do assistente (`wizard-sidebar.bmp` e `wizard-header.bmp`).
- `packaging/coffee_expo_apk_builder.spec` — especificação `PyInstaller` em modo `onedir`.
- `packaging/installer.iss` — script **Inno Setup 6** personalizado em Português do Brasil (sem exigir privilégios de administrador por padrão).
- `packaging/build_release.py` — gera ativos, empacota o executável, compila o instalador e escreve `dist/release/SHA256SUMS.txt`.

Com `PyInstaller`, `Pillow` e `Inno Setup 6` instalados, execute quando desejar gerar o instalador localmente:

```powershell
python packaging\build_release.py
```

---

## Fluxo de build e validação

1. **Selecionar projeto:** escolha a pasta do projeto Expo (seletor próprio com detecção automática de projetos Expo).
2. **Diagnosticar e provisionar:** confira Node.js, JDK 17, Android SDK, Gradle Wrapper e espaço em disco. Se faltarem ferramentas, clique em **Baixar e configurar**, revise o destino e aceite a licença oficial do Android SDK.
3. **Configurar compilação:** escolha **ARM64** (mais rápido e leve) ou **Universal**, defina o destino de exportação e ative o **Modo econômico de memória** em máquinas com pouca RAM livre.
4. **Gerar APK:** o aplicativo executa `android\gradlew.bat :app:assembleRelease` injetando `JAVA_HOME`, `ANDROID_HOME`, `ANDROID_SDK_ROOT` e `GRADLE_USER_HOME` exclusivamente no subprocesso do build.
5. **Exportar ou instalar:** confira assinatura, pacote, versão, ABI e bundle JavaScript na tela de conclusão; exporte com segurança ou instale via `adb install -r` em um aparelho autorizado na aba **Dispositivos**.

---

## Auto-Update oficial via GitHub Releases

Na aba **Configurações > Atualizações do aplicativo**, é possível ativar ou desativar a checagem silenciosa ao iniciar e verificar manualmente por novas releases em `https://github.com/sAlly-19/Coffee-Expo-Apk-Builder/releases`.

- Apenas URLs HTTPS oficiais da release publicada são aceitas.
- O download exige a presença do manifesto `SHA256SUMS.txt` e valida o hash SHA-256 do instalador antes de liberar o botão **Executar instalador**.
- O aplicativo nunca reinicia ou inicia o instalador automaticamente sem confirmação explícita e bloqueia a instalação enquanto houver build ativo.

---

## Dados locais e privacidade

Todos os dados do aplicativo ficam isolados no perfil do usuário sem alterar variáveis globais do Windows:

- `%LOCALAPPDATA%\Coffe\Coffe Expo Apk Builder\preferences.json`: preferências, caminhos e tema.
- `%LOCALAPPDATA%\Coffe\Coffe Expo Apk Builder\history.sqlite3`: histórico de compilações.
- `%LOCALAPPDATA%\Coffe\Coffe Expo Apk Builder\logs\application.jsonl`: eventos estruturados com rotação e caminhos sanitizados.
- `%LOCALAPPDATA%\Coffe\Coffe Expo Apk Builder\logs\<tentativa>.log`: saída completa de cada compilação ou provisionamento.
- `%LOCALAPPDATA%\Coffe\Coffe Expo Apk Builder\updates\`: instaladores baixados e verificados por SHA-256.
- `%LOCALAPPDATA%\CoffeApkBuilder\toolchains\`: JDK 17 e Android SDK gerenciados.
- `C:\cg\` (ou `%LOCALAPPDATA%\cg\` como fallback): cache Gradle curto dedicado para proteção contra `MAX_PATH`.

O botão **Gerar relatório de diagnóstico** exporta arquivos JSON/TXT sanitizados sem caminhos pessoais nem tokens.

---

## Solução de problemas comuns

- **Erro de memória / pagefile (`LLVM ERROR: out of memory`):** ative **Modo econômico de memória** na tela principal ou em **Configurações > Modo de memória do build** para limitar workers paralelos.
- **Erro de caminho longo (`Filename longer than 260 characters` no CMake/Ninja):** mantenha o cache Gradle curto em `C:\cg` (ou `%LOCALAPPDATA%\cg`) clicando no alerta da aba **Ambiente** ou no botão **Mudar cache Gradle para `C:\cg` e tentar novamente** na tela de falha, e evite pastas de projeto dentro da Área de Trabalho ou OneDrive.
- **Dispositivo Android não aparece em Dispositivos:** confirme Depuração USB ativada no aparelho e aceite a chave RSA do ADB no celular após clicar em **Atualizar dispositivos**.

---

## Testes

```powershell
python -m compileall -q src packaging
$env:PYTHONPATH = "src"; python -m unittest discover -s tests -v
```

---

## Licença

Distribuído sob a licença MIT. Consulte [LICENSE](LICENSE).

**Café - Sistemas & Softwares**
