# Hotfix — respostas de Invasões sem botões

Autorização explícita do proprietário em 06/10/2026: corrigir e publicar o erro
do botão **Enviar foto real** em CDD/P2. A falha foi reproduzida offline usando
o `discord.Webhook` verdadeiro, sem rede, dados reais ou credenciais:
`TypeError: expected view parameter to be of type View or LayoutView, not NoneType`.

`send_text` incluía `view=None` em toda resposta. O Discord.py exige omitir o
argumento quando não há componentes. Isso também afetava confirmações sem botões
e relatórios longos em anexo. Corrigir somente esse helper; preservar respostas
privadas, allowed_mentions.none e views existentes. Não alterar templates, dados,
ACLs, canais, dependências, outros módulos ou promover backlog de main/PR46.

## Gates

- [x] Regressão com SDK real, HTTP substituído somente no limite de rede.
- [x] UX/runtime relacionados e lint.
- [x] Preimagem real; stage de uma fonte; backup e bootstrap isolado.
- [x] Revisão independente do corte/recovery quando prática.
- [x] Hash publicado, Online, health200, heartbeat/painéis/templates preservados.

Validação: **54 passed**, nove deprecações conhecidas de labels, Ruff passou.
Oito testes novos cobrem rejeição original pelo SDK, texto20/1900/1901 com/sem
view e o callback **Enviar foto real**. Somente `execute_webhook` é interceptado:
validação/serialização reais acontecem antes de alcançar esse limite sem HTTP.

Ensaio remoto isolado: SDK2.7.1, cogs26, schema98/integridadeok/FK0, texto e anexo
aprovados pelo SDK. Revisão independente sem achados bloqueadores. Preimagem
`a2657d38bf076fd4349b5aadf319b40d62af79aef87808980e748c4c0d4436c1`;
fonte instalada SHA256
`5c45c9c72a00e2324d48ed4fd8818a1262b0c3debf4c470991bba6ef4c4eb4a9`.
36 fontes/assets/config/dependências protegidos permaneceram byte-idênticos.

Backup consistente: `data/security_backups/choque_bgr-20261006T183623Z.db`, SHA256
`1433992ba0b7d01a77aeb38cf13a724728abfb84735dbda34fc4472f80ec597c`.
Backup de código: `data/security_backups/invasion-text-code-20261006.zip`, SHA256
`ee78f7f40db88c1d25d31f0a2e516d634db6f3497fcea8a5a2d8e2e97d10b734`.
Stage/prova: `/home/user_discloud/_invasion_text_hotfix_20261006`; diretório0700
e cópia de DB0600. Instalação atômica com rollback do único arquivo em falhas.
Recuperação posterior deve restaurar somente a fonte desse backup e reiniciar
mediante autorização, sem restaurar banco, apagar canais ou desfazer templates.

Verificação final real: hash acima conferido, 36 hashes protegidos iguais, ACLs
das sete superfícies iguais ao journal aprovado, ambos os painéis reais mantidos
(admin5/member3), CDD ACTIVE/fotos7 e JACARE ACTIVE/fotos14. Configuração dos tickets
continua no canal1557082183309594704 e TRANSCRIPT_ONLY. Banco schema98/integridadeok/FK0.
Instância Online, API HTTP200, restart autorizado em
**2026-10-06T18:38:05.583813584Z** (15:38:05 em America/Sao_Paulo).
Heartbeat observado depois do restart com timestamp1791311951848 e idade15,4s.

Nenhum upload/operação fictício foi criado em membros reais. O caminho do botão foi
testado com SDK real offline; o proprietário deve reabrir o painel para testar a
interação humana, pois menus efêmeros antigos podem perder callbacks após restart.
Não houve promoção de main/PR46 nem inclusão de `scripts/full_release.py`.
