# TÍZIA

Site de chat (HTML, CSS e JavaScript) ligado a um motor HTTP escrito em Python,
usando apenas a biblioteca padrão do Python. O navegador guarda as conversas
localmente; o motor não armazena histórico nem usa contas.

## Iniciar no Windows

1. Inicie o Apache no XAMPP.
2. Execute `motor/iniciar.bat` ou, na pasta do projeto, `python -m motor`.
3. Abra `http://localhost/ia/`.

O motor escuta somente em `127.0.0.1:8765`; ele não é um servidor público.
`GET http://127.0.0.1:8765/api/health` mostra se um modelo local opcional foi
configurado. A conversa e a pesquisa precisam do motor ativo.

## O que funciona agora

- Saudações e identificação transparente das capacidades do motor, sem instalar
  modelos ou bibliotecas.
- Criação local de imagens vetoriais a partir de descrições simples, apresentada
  diretamente no chat como SVG. Nenhuma API externa ou modelo de geração é usado.
- Análise local de arquivos de imagem com Pillow: largura, altura, formato,
  orientação, brilho e cores dominantes. O reconhecimento semântico de objetos
  ainda exige um modelo de visão local.
- Análise estática básica de código: sintaxe Python e verificação de delimitadores
  em outras linguagens. Correções complexas não são inventadas sem um modelo.
- Classificação de intenção, validação do contexto e API JSON local.
- Pesquisa real na Wikipédia em português, com excertos e links identificados.
  Quando não há modelo, uma pergunta comum tenta consultar a Wikipédia; os
  resultados são apresentados como trechos, não como uma resposta sintetizada
  por inteligência artificial.
- Para perguntas prováveis no chat, a interface inicia uma prévia da busca após
  800 ms sem digitação e pelo menos três palavras. Ao enviar a mesma pergunta,
  reaproveita os resultados recentes para evitar uma segunda consulta. As fontes
  são marcadas como enciclopédicas secundárias, não como fontes primárias.
- Formatação de respostas de modelos locais em blocos de código copiáveis,
  inclusive vários arquivos em uma única resposta. O site não salva nem executa
  o código gerado.
- Dois modos de conversa: chat normal e modo Drama. Com um modelo conectado, o
  modo Drama escreve um roteiro por resposta, com cenas, falas, marcações de
  tempo e botão para continuar a história em novos episódios, instruídos para
  duração estimada máxima de 2 minutos cada.
- Histórico de até 40 conversas no `localStorage` do navegador. O histórico é
  particular daquele perfil e origem; não sincroniza entre navegadores. As
  mensagens e o contexto necessário são enviados ao motor local para responder,
  mas o motor não persiste essas conversas.
- Base de conhecimento extensível por arquivos `.md` e `.txt` em
  `motor/conhecimento/`.

## Limite importante sobre inteligência

Python e regras escritas manualmente não substituem um modelo de linguagem:
sem um modelo treinado, o motor não consegue conversar livremente, sintetizar
pesquisas nem inventar código corretamente para qualquer solicitação. Nesse
caso ele responde saudações, pesquisa fontes e informa suas limitações. O
projeto não apresenta essas capacidades como uma IA completa.

O modo Drama gera roteiros em texto, não vídeos MP4. O limite de 2 minutos é
uma orientação de duração estimada para o roteiro; ele ainda não envia os
roteiros automaticamente ao Estúdio de vídeo. É necessário conectar um modelo
de linguagem para produzir os episódios.

## Estúdio de vídeo com clipes de banco

O modo **Estúdio de vídeo** monta um MP4 vertical ou horizontal com clipes
buscados no Pexels e/ou Pixabay. Cada episódio solicitado pode ter de 10 a 120
segundos. Esta primeira montagem é silenciosa e usa footage existente: não gera
atores/cenas por IA, não cria narração e não transforma roteiro em cenas
automaticamente. Os créditos dos autores e links de origem acompanham o vídeo.
As buscas são mantidas em cache na memória do motor por 24 horas.

Requisitos:

1. Instale o FFmpeg para Windows e coloque `ffmpeg.exe` no `PATH`; confirme com
   `ffmpeg -version` e reinicie o motor.
2. Crie uma chave gratuita no Pexels e/ou Pixabay; no Pixabay, a documentação
   pede cache das consultas e atribuição quando os resultados forem exibidos.
3. Configure as chaves somente no ambiente do Windows, nunca no site:

```powershell
$env:TIZIA_PEXELS_API_KEY = "sua-chave-pexels"
$env:TIZIA_PIXABAY_API_KEY = "sua-chave-pixabay"
python -m motor
```

O motor não possui chaves por padrão e não busca tokens de terceiros. O endpoint
`GET /api/video/providers` mostra apenas se cada serviço está configurado e se
o FFmpeg foi encontrado. Os MP4 gerados ficam em `motor/output/videos/` e são
baixados pela rota local `/api/video/{id}`.

Se você optar por um servidor de inferência local independente, configure
`TIZIA_MODEL_URL` como um endpoint compatível com
`/v1/chat/completions` em `localhost`, `127.0.0.1` ou `::1`. Não há dependência
obrigatória de Ollama, serviço pago ou pacote Python externo. Sem essa opção,
o motor continua a fornecer a API, a classificação, a pesquisa e os limites
reais descritos acima.

A pesquisa usa a API pública da Wikipédia: não exige conta, mas a consulta é
enviada à Wikipédia e requer internet. Ela não é uma busca em toda a web.
Na prévia ao digitar, somente perguntas prováveis são enviadas; trechos parciais
podem ser pesquisados se você pausar a digitação por 800 ms.

## Central Multi-IA (configuração inicial)

O seletor ao lado do botão **Pensar** permite escolher o modelo local, OpenAI,
Claude ou Gemini; os provedores sem chave aparecem como indisponíveis. O status
do seletor mostra qual modelo será usado no modo Automático e avisa quando um
provedor remoto pode gerar cobrança. Automático usa `TIZIA_DEFAULT_PROVIDER`
quando ele está configurado; senão, prefere o modelo local e depois o primeiro
provedor remoto configurado. Depois de escolher um provedor para uma solicitação,
a TÍZIA não alterna silenciosamente para outro quando há erro, limite ou falta
de créditos. Codex é mostrado como indisponível porque a integração oficial ainda
não foi conectada.

Configure uma chave no ambiente do Windows antes de iniciar o motor. Exemplo em
PowerShell (a chave fica apenas na sessão atual do terminal):

```powershell
$env:TIZIA_OPENAI_API_KEY = "sua-chave"
$env:TIZIA_DEFAULT_PROVIDER = "openai"
python -m motor
```

Variáveis disponíveis:

- `TIZIA_OPENAI_API_KEY` e opcionalmente `TIZIA_OPENAI_MODEL`
  (padrão: `gpt-6.2-sol`).
- `TIZIA_ANTHROPIC_API_KEY` e opcionalmente `TIZIA_ANTHROPIC_MODEL`
  (padrão: `claude-sonnet-5-5`).
- `TIZIA_GEMINI_API_KEY` e opcionalmente `TIZIA_GEMINI_MODEL`
  (padrão: `gemini-4-hydrogen`).
- `TIZIA_DEFAULT_PROVIDER`: `local`, `openai`, `anthropic` ou `gemini`.

Depois de alterar variáveis, reinicie o motor. O endpoint
`GET /api/providers` informa apenas nome, modelo e se há configuração; nunca
retorna as chaves. A chave não deve ser colocada no HTML, JavaScript ou enviada
pelo navegador. O uso de APIs externas pode gerar cobranças conforme a conta e
o modelo do provedor. Esta etapa não consulta saldo, não contabiliza custos ou
tokens e não impõe limites de uso: confira essas informações diretamente com o
provedor. Sem credenciais configuradas, os conectores remotos não podem ser
testados ao vivo.

## Estrutura do motor

- `motor/server.py` e `motor/api.py`: servidor HTTP local, CORS limitado a
  origens locais, validação JSON e rotas `/api/chat`, `/api/research` e
  `/api/health` e `/api/providers`.
- `motor/conversation.py`: coordenação de conversa, pesquisa e modelo opcional.
- `motor/intents.py`: classificação de intenção.
- `motor/history.py` e `motor/context.py`: validação de histórico e contexto
  recebido do navegador.
- `motor/search.py`: pesquisa com `urllib` e fontes citadas.
- `motor/knowledge.py` e `motor/conhecimento/`: recuperação de material local.
- `motor/programming.py` e `motor/formatting.py`: identificação de linguagem e
  conversão de blocos Markdown para campos JSON copiáveis.
- `motor/model.py`: adaptador opcional para um servidor de modelo local na
  própria máquina.
- `motor/providers.py`: conectores remotos OpenAI, Claude e Gemini, com
  streaming, erros explícitos e sem fallback automático.
- `motor/video_studio.py`: busca moderada e cacheada no Pexels/Pixabay,
  download validado por domínio e montagem de MP4 com FFmpeg.
- `motor/tests/`: testes com `unittest`, sem instalação de dependências.
