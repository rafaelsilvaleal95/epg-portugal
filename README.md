# EPG Portugal · v1.0

Projeto de guia de programação XMLTV, sem qualquer stream, conta IPTV, playlist ou palavra-passe. Recolhe metadados das fontes autorizadas, seleciona um guia por canal e produz `epg.xml.gz`, `epg.xml`, `channels.txt`, `status.json` e um painel estático com pesquisa.

## Antes de publicar

GitHub Pages gratuito num repositório público significa que o guia e o código estarão acessíveis a qualquer pessoa. Confirma que as fontes permitem a recolha automatizada e a republicação dos metadados antes de ativar a publicação pública. Caso contrário, desativa essas fontes em `sources.json` e utiliza fontes autorizadas ou um servidor privado. Nunca carregues a tua playlist particular no GitHub: pode conter credenciais. O projeto não necessita dela.

Fontes configuradas para teste: EPGShare01 Portugal, FreeEPG Portugal, espelho PT1 do M3U Edit e guias MEO/NOS do M3U Edit. O espelho PT1 pode usar a mesma origem de dados que o EPGShare01 e os três endereços M3U Edit partilham o mesmo alojamento. Não há garantia de continuidade. No teste de 1 de janeiro de 2027, a combinação produziu 198 canais e 23 824 programas; os guias MEO/NOS não devolveram programação válida nas próximas 24 horas. O teste não publicou o guia. A permissão de republicação pública não foi confirmada; FreeEPG disponibiliza o feed para utilização em players, mas a sua página legal exige consentimento para redistribuição fora dos limites legais. Consulta https://free-epg.de/impressum antes de ativar a publicação.

## Ativar a publicação no GitHub

O repositório já contém o código e a workflow. Por segurança, a primeira execução testa as fontes e o gerador, mas **não publica os dados**. A workflow nos pushes à branch main testa a recolha; os dados de programação ficam apenas no runner temporário e publica-se um painel agregado de estado quando o GitHub Pages está configurado. Confirma os resultados em **Actions**.

1. Confirma a autorização de recolha automatizada e de republicação pública dos dados das fontes habilitadas em `sources.json`. Desativa qualquer fonte que não permita essa utilização.
2. Configura **Settings → Pages → Build and deployment → Source → GitHub Actions**.
3. Vai a **Settings → Secrets and variables → Actions → Variables → New repository variable**. Cria `EPG_PUBLICATION_ENABLED` com valor `true` apenas depois do passo 1. Esta variável habilita o deploy público; sem ela, não há publicação.
4. Abre **Actions → Atualizar EPG Portugal → Run workflow → main → Run workflow** e verifica a conclusão. A primeira execução precisa de conseguir aceder a pelo menos 15 canais com programação válida. O primeiro backup ainda não existe e a sua indisponibilidade é esperada.
5. O endereço real é o que aparece em **Settings → Pages**, depois do primeiro deploy. Normalmente fica assim: `https://rafaelsilvaleal95.github.io/epg-portugal/`. Acrescenta `epg.xml.gz` para a fonte XMLTV.
6. No TiviMate, adiciona o URL em **Definições → EPG → Fontes EPG**, associa-o à playlist e atualiza o EPG. Ajusta as associações usando a coluna `tvg-id` do painel se necessário. Os nomes de menu podem variar com a versão do TiviMate e algumas opções podem exigir Premium.

## Automatização

Com a publicação habilitada, a workflow corre aproximadamente a cada seis horas, às :17 (UTC), e pode correr manualmente. Os agendamentos podem sofrer atrasos. O GitHub pode desativar workflows agendadas em repositórios públicos sem atividade por 60 dias; verifica a data do painel periodicamente e reativa em Actions se necessário. Documentação: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule

O script tenta cada fonte independentemente, escolhe por canal a programação que cobre mais tempo nas próximas 24 horas, elimina duplicados e rejeita entradas com horários inválidos, sem títulos ou expiradas. Em caso de empate, prefere dados novos e depois a ordem das fontes. O último EPG publicado é uma fonte de backup apenas se ainda tiver programas válidos; se não houver nenhuma fonte externa utilizável ou menos de 15 canais válidos, a publicação falha de propósito, deixando a versão anterior online. O painel indica a data e o estado da última geração bem-sucedida, não uma monitorização contínua. Quando a publicação do XMLTV está desativada, o agendamento valida as fontes e publica apenas o painel agregado de estado, sem disponibilizar horários, títulos ou descrições de programas. A versão anterior não inventa programação e expirará se nenhuma fonte voltar a funcionar.

## Correspondência de canais

IDs são estáveis para nomes normalizados: RTP 1 → `rtp1.pt`, SIC Notícias → `sicnoticias.pt`. Sufixos de qualidade são ignorados; variantes regionais e timeshift são mantidas quando identificáveis pelo nome. A correspondência conservadora não garante que todos os canais sejam associados corretamente ou que não haja colisões de nomes. Inspeciona `channels.txt` após o primeiro deploy. Podes usar `aliases` para nomes equivalentes e `id_overrides` para uma associação manual com chave `Nome da fonte:ID original` e valor igual ao identificador canónico desejado. Não alteres IDs existentes sem necessidade, pois o TiviMate usa-os. Se quiseres adaptar a M3U, faz isso localmente, nunca publique as credenciais.

## Teste local

Python 3.10+ sem bibliotecas externas:

```powershell
python -m unittest discover -s tests -v
python generate.py
```

Os testes usam exclusivamente dados fictícios e verificam a normalização, a seleção da fonte, a rejeição de informação expirada, a geração XML/gzip e a leitura do último guia. O segundo comando necessita de Internet e gera a pasta `public`, que não deve ser carregada manualmente. A publicação online só é confirmada depois de uma workflow bem-sucedida na conta do utilizador.
