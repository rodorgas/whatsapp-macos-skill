# whatsapp-macos-skill

[English](README.md)

Leia e mande mensagens de WhatsApp pelo seu Mac, como você mesmo, pela linha de comando ou por um agente de IA como o Claude Code. Sem API do WhatsApp Business, sem intermediário pago, sem automação de navegador.

- **Leitura:** consulta o banco de dados local do WhatsApp Desktop, só para leitura. Nada é marcado como lido.
- **Envio:** passa por um Atalho do macOS que chama a própria ação "enviar mensagem" do WhatsApp para a Siri, a mesma usada quando você dita uma mensagem.
- Cada envio é conferido no banco local, para saber se a mensagem chegou mesmo na conversa certa.

> [!WARNING]
> **Não tem relação com o WhatsApp nem com a Meta. Use por sua conta e risco.**
> Este projeto provavelmente contraria os [Termos de Serviço do WhatsApp](https://www.whatsapp.com/legal/terms-of-service), que proíbem acessar o serviço por meios automatizados ou não autorizados e fazer engenharia reversa dele. O WhatsApp também [diz que não permite](https://faq.whatsapp.com/361005896189245/) mensagens em massa ou automáticas, e pode banir contas que considere em violação. O software vem sem garantia nenhuma (veja a [LICENSE](LICENSE)). Você responde pelo uso que fizer dele e por cumprir a lei do lugar onde mora.

## Por quê

Muita gente precisa do WhatsApp para a vida comum: marcar consulta, falar com o locador, contestar uma multa. Às vezes é o único canal que a empresa oferece. Mesmo assim, o único jeito oficial de mandar mensagem por software é a plataforma do WhatsApp Business, feita para empresas e cobrada como tal.

Este projeto é para uma pessoa usando a própria conta:

- **Tecnologia assistiva.** Quem não consegue usar teclado ou tela sensível ao toque pode ditar para um assistente, revisar o texto e mandar.
- **Assistente pessoal.** Um agente de IA rascunha respostas e acompanha uma clínica ou um robô de atendimento; você aprova cada mensagem antes de ela sair.
- **Mãos ocupadas.** Você está no metrô ou cozinhando e quer mandar uma resposta ou um resumo de uma conversa.

**Não** é ferramenta de disparo em massa, marketing ou spam. As instruções para o agente exigem sua aprovação antes de cada envio, e é assim que ele deve ser usado.

## Requisitos

- macOS 12 ou mais novo (usa o comando `shortcuts`).
- O **app nativo do WhatsApp para Mac** (da App Store ou de whatsapp.com), com a conta conectada. O WhatsApp Web no navegador não serve.
- Python 3 (o das Ferramentas de Linha de Comando do Xcode basta). Ler e mandar não precisam de pacote extra.

## Instalação

### Com o CLI `skills`

```sh
npx skills add rodorgas/whatsapp-macos-skill -g
```

Funciona com Claude Code, Codex, Cursor e os outros agentes que o [CLI `skills`](https://github.com/vercel-labs/skills) suporta. Ele copia só a skill. Na primeira vez que você pedir um envio, o agente gera o Atalho e o abre, e você clica em **"Adicionar Atalho"**.

### Com o instalador

```sh
git clone https://github.com/rodorgas/whatsapp-macos-skill.git
cd whatsapp-macos-skill
./install.sh            # instala a skill em ~/.claude/skills/whatsapp
```

Para instalar em outro lugar, passe a pasta de skills: `./install.sh ~/meu-agente/skills`.

O instalador:

1. Copia a skill (`SKILL.md` e os scripts).
2. Gera o Atalho "WhatsApp Send (zap)" e o abre. **Clique em "Adicionar Atalho".**
3. Testa a leitura. O macOS pode perguntar se o seu terminal pode acessar dados de outros apps: permita. Se a leitura ainda falhar, dê Acesso Total ao Disco para o app de terminal (Ajustes do Sistema > Privacidade e Segurança).

No primeiro envio, o macOS pode pedir para o Atalhos usar o WhatsApp. Permita.

## Uso

### Com um agente de IA

No Claude Code, a skill entra sozinha quando você pede coisas como "o que a Ana falou no zap?" ou "responde para a clínica que terça dá". O [`SKILL.md`](skills/whatsapp/SKILL.md) ensina o agente a achar o destinatário certo, pedir sua aprovação, mandar e conferir. Outros agentes podem usar o mesmo arquivo como instrução.

### Pelo terminal

```sh
WA="python3 -I $HOME/.claude/skills/whatsapp/scripts/wa.py"

$WA chats                       # conversas recentes
$WA chats ana                   # conversas com "ana" no nome
$WA read "Ana Silva" --limit 20 # últimas mensagens de uma conversa
$WA search "boleto"             # mensagens que contêm um texto

$WA resolve "Ana Silva"         # um contato -> send_to + expect
$WA lookup 5511987654321        # um número fora dos contatos -> send_to + expect
$WA send --to <send_to> --expect <expect> --text "Oi! Vou atrasar 10 min."
$WA status --text "Oi! Vou atrasar 10 min."    # onde ela foi parar?
```

Todo comando imprime JSON.

**Rode sempre `resolve` ou `lookup` antes de mandar.** O número da conta de WhatsApp de um contato muitas vezes é diferente do número salvo na agenda (no Brasil, contas antigas não têm o 9 extra), e muitos números migraram para um novo tipo de conta (`@lid`). Mandada para a forma errada, a mensagem aparece como enviada e depois fica pendente para sempre. O `lookup` abre um link `whatsapp://send?phone=…` sem texto, o que faz o WhatsApp buscar a conta ativa. Nada é enviado. O `send` só responde `verified: true` quando exatamente uma cópia chegou na conversa esperada e continuou enviada.

### Áudios (opcional)

O `transcribe.py` transcreve os áudios de uma conversa no seu Mac com o [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Nada sai da máquina.

```sh
brew install ffmpeg
pip3 install faster-whisper
python3 -c "from faster_whisper import WhisperModel; WhisperModel('medium')"   # baixa o modelo uma vez
python3 -I ~/.claude/skills/whatsapp/scripts/transcribe.py "Ana Silva" --lang pt
```

## Limitações

- Só texto. Nada de foto, arquivo ou áudio.
- Não manda para grupos: a ação do WhatsApp só aceita número de telefone.
- Não aperta botões de robô; mande o texto do botão como mensagem.
- Depende da estrutura interna do banco do WhatsApp Desktop, que pode mudar em qualquer atualização.

## Configuração

`ZAP_SHORTCUT` muda o nome do Atalho, tanto no instalador quanto nos scripts.

## Como funciona

- O `wa.py` abre os arquivos SQLite em `~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared/` em modo só leitura.
- O `build_shortcut.py` gera um Atalho que recebe `{"phone", "text"}` e roda **Enviar Mensagem** com o WhatsApp como app (o `INSendMessageIntent` do WhatsApp), e depois o assina com `shortcuts sign`.
- O `wa.py send` roda esse Atalho com `shortcuts run` e depois observa o banco por até um minuto para confirmar a mensagem.

## Licença

[MIT](LICENSE)
