# Changelog

Todas as mudanças notáveis do **Coffee Expo Apk Builder** são documentadas neste arquivo.

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto adota [Versionamento Semântico (SemVer)](https://semver.org/lang/pt-BR/).

## [1.0.0] - 2026-12-02

### Adicionado
- **Auto-update oficial via GitHub Releases:** verificação silenciosa opcional ao iniciar e verificação manual em Configurações, exibindo notas da versão em modal próprio (`UpdateDialog`), download com barra de progresso, verificação obrigatória de checksum `SHA256SUMS.txt` e confirmação explícita antes de abrir o instalador.
- **Instalador Windows personalizado (scripts em `packaging/`):** empacotamento `PyInstaller` em modo `onedir` + script `Inno Setup 6` em Português do Brasil com identidade visual Coffee (`coffee-icon.ico`, `wizard-sidebar.bmp`, `wizard-header.bmp`) e geração automática de `SHA256SUMS.txt` via `packaging/build_release.py`.
- **Animação de ondas de radar no banner `PROJETO ATIVO`:** anéis concêntricos animados suavemente enquanto o aplicativo aguarda a compilação, pausando automaticamente durante builds ativos, em abas ocultas ou quando `Reduzir animações` está ativado.
- **Botão `Nova compilação` no estado concluído:** permite retornar diretamente à tela de configuração após validar ou exportar um APK gerado.

### Alterado
- **Identidade visual `Coffee.`:** novo ícone vetorial unindo xícara de café e cubo isométrico (`coffee-cube`), aplicado no cabeçalho lateral, janela, barra de tarefas e ativos do instalador, com tipografia corrigida para `Coffee.`.
- **Fluxo 100% real de compilação:** remoção completa da barra de estados simulados e da prévia demonstrativa na interface principal e na aba de Compilações.

### Corrigido
- Estabilidade de animações Qt na navegação lateral (`Sidebar`) e empilhamento de páginas (`AnimatedStackedWidget`), evitando erro de objeto C++ já deletado (`QPropertyAnimation`).
- Encerramento seguro da thread de provisionamento (`ToolchainSetupDialog`), garantindo exibição do estado verde final com botão `Concluir` e preservando o app ativo ao concluir instalações.
- Suporte completo a caminhos curtos de cache Gradle no Windows (`%LOCALAPPDATA%\cg`) para evitar falhas de limite `MAX_PATH` (260 caracteres) no CMake/Ninja, além de controle de paralelismo de memória C++/NDK (`--max-workers` e `CMAKE_BUILD_PARALLEL_LEVEL`).
