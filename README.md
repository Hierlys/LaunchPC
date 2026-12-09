<p align="center">
  <img src="assets/banner.jpeg" alt="LaunchPC" width="100%">
</p>

# LaunchPC

Launcher de jogos para **Windows** que abre quando você conecta o controle e é navegado só por ele: sem teclado e sem mouse. Feito em Python (pygame-ce) e pensado para ser leve.

> Projeto pessoal e em evolução. Feedback e *issues* são bem-vindos.

## Recursos

- **Abre pelo controle:** conecte o controle e aperte o botão **Home/Guide**, ou aperte juntos **L1 + L2 + R1 + R2 + L3 + R3**, para chamar o launcher. Também abre com **Ctrl+Alt+J** (atalho criado pelo instalador).
- **Qualquer jogo `.exe`**, mais jogos da **Microsoft Store** (Minecraft, por exemplo).
- **Varredura de pastas:** procura executáveis de jogos, deixa você escolher da lista e trocar o `.exe` de um jogo.
- **Detalhes do jogo:** tempo jogado, caminho do executável e informações de cada jogo.
- **Busca** e capas automáticas (usa o ícone do `.exe` quando não há imagem).
- **Visual:** fundos animados em ondas ou estáticos, cores do launcher (Xbox, PlayStation, minimalista…), tema claro/escuro, sons e música ambiente opcionais.
- **Backup e restauração:** exporta lista de jogos, capas e configurações para uma pasta (pendrive, por exemplo). No PC novo, importe e use **Reencontrar jogos neste PC** para corrigir os caminhos.
- **Economia de energia:** em notebook, só entra em modo econômico quando a bateria está **baixa** (≤ 20%). Ligado na tomada ou com bateria boa, funciona normalmente.
- Funciona em segundo plano (`--oculto`) e pode iniciar com o Windows.

## Instalação

1. Abra a aba **[Releases](../../releases)** e baixe **`Instalar_LaunchPC.exe`**.
2. Dê dois cliques. Não pede administrador e instala só para o seu usuário em `%LOCALAPPDATA%\Programs\LauncherControle`.
3. Marque as opções que quiser (iniciar com o Windows, atalho na Área de Trabalho) e conclua.

Prefere não instalar? Baixe `LaunchPC_portatil.zip`, extraia e abra `LaunchPC.exe`.

> **Aviso do Windows/antivírus:** como o programa não é assinado digitalmente, o SmartScreen pode mostrar "Windows protegeu o computador". Clique em *Mais informações → Executar assim mesmo*. Programas empacotados com PyInstaller às vezes são marcados por engano; o código-fonte está todo aqui para você conferir.

### Atualizar e desinstalar

- **Atualizar:** rode o instalador novo por cima. Seus jogos e configurações são mantidos.
- **Desinstalar:** *Configurações → Aplicativos*. Ele pergunta se você quer apagar também seus dados.

## Rodando pelo código-fonte

Requisitos: Windows 10/11 e Python 3.10 ou superior.

```bat
py -m pip install -r requirements.txt
py launchpc.pyw
```

## Gerando o instalador

No Windows, com Python instalado, dê dois cliques em `installer\gerar_instalador.bat` (ele instala as dependências, gera o programa com PyInstaller e cria o instalador com o [Inno Setup](https://jrsoftware.org/isdl.php)). O resultado fica em `Output\Instalar_LaunchPC.exe`.

Para publicar uma versão no GitHub:

```bat
git tag v1.0.0
git push --tags
```

O workflow em `.github/workflows/release.yml` gera o instalador e o anexa automaticamente à Release.

## Seus dados

O launcher guarda tudo ao lado do programa. Estes arquivos são pessoais e **não** vão para o repositório (estão no `.gitignore`):

| Arquivo/pasta | Conteúdo |
|---|---|
| `jogos.json` | sua lista de jogos |
| `config.json` | configurações |
| `capas/` | capas e caches |
| `backups/` | backups criados pelo launcher |
| `launcher.log` | registro de eventos, útil para reportar problemas |

## Problemas conhecidos

- Alguns jogos antigos podem se comportar de forma diferente quando abertos pelo launcher empacotado e pelo `.pyw`. Se acontecer, abra **Personalização → Abrir jogos** e alterne entre *Isolado* e *Direto*, e anexe o `launcher.log` ao abrir uma *issue*.
- Somente Windows. Não há planos de versão para Linux ou macOS.

## Contribuindo

Veja [CONTRIBUTING.md](CONTRIBUTING.md). Em resumo: abra uma *issue* descrevendo o problema (com o `launcher.log`) ou envie um *pull request* pequeno e focado.

## Licença

[MIT](LICENSE) © 2026 Hierlys. O LaunchPC não tem relação com os jogos que abre nem com Microsoft, Valve, Sony ou outras marcas citadas.
