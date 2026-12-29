# Sessão única por conta

[Español](sesion-unica.md) | [English](sesion-unica-en.md) | [Português](sesion-unica-pt.md) | [Français](sesion-unica-fr.md)

Cada conta do VIE tem apenas uma sessão ativa por vez. Quando a mesma conta conclui um login em outro dispositivo, a sessão anterior deixa de funcionar na requisição seguinte. Este documento explica o fluxo para pessoas usuárias e suporte: o que o dispositivo deslocado vê, como se comporta com 2FA, quais ações encerram a sessão e como reverter a mudança.

## O que significa «sessão única»

A conta é pessoal: não foi feita para ser usada ao mesmo tempo em dois postos. O login completo mais recente vence. Considera-se completo quando a pessoa digita a senha e, se a conta tiver 2FA ativo, também supera o segundo fator com o app ou com um código de backup.

Ao concluir esse login, o servidor emite uma sessão nova e substitui a anterior. O dispositivo anterior só descobre na requisição seguinte: uma página o redireciona para `/login` e uma ação JSON responde `401`. Em ambos os casos precisa entrar de novo para continuar; ao fazer isso, encerra a sessão que estava ativa no outro dispositivo.

```mermaid
sequenceDiagram
  participant A as Dispositivo A
  participant S as Servidor
  participant B as Dispositivo B
  A->>S: Conclui o login (senha e 2FA se aplicável)
  S-->>A: Sessão vigente
  Note over A,B: A conta admite apenas uma sessão ativa
  B->>S: Conclui o login (senha e 2FA)
  S-->>B: Sessão nova; a anterior é substituída
  A->>S: Próxima requisição
  S-->>A: Redireciona para /login ou responde 401
```

## O que o dispositivo deslocado vê

- Em `/login` aparece um aviso fixo com `role="alert"`: «Sua conta entrou em outro dispositivo e esta sessão foi encerrada. Se você estava preenchendo algo, esses dados não foram salvos. Se não foi você, altere sua senha.»
- O aviso continua visível se `/login` for recarregado ou se uma tentativa de login falhar. Ele desaparece quando o login é concluído com sucesso.
- Nas ações que enviam dados sem recarregar a página (por exemplo, salvar um formulário ou um botão de uma tabela), o app mostra um erro com o detalhe de que a sessão foi substituída e pede para entrar de novo; não apresenta como um vencimento normal de sessão.
- O que a pessoa estava preenchendo naquele dispositivo não é salvo. Se for trocar de dispositivo no meio de uma tarefa, convém salvar antes.
- Se não reconhece o login, deve alterar a senha em **Meu perfil** ou pedir à administração que a atribua; a alteração encerra todos os cookies da conta.
- Ao entrar de novo, a pessoa chega à página inicial do seu papel, não à tela onde estava.
- O aviso de «outro dispositivo» só aparece quando a sessão foi substituída por um login completo. Se a sessão terminou por sair, por reinício de 2FA pela administração, desativação, troca de senha ou por um cookie anterior ao deploy, o app pede para entrar de novo sem esse aviso.

## Com 2FA ativo

Quando a conta tem 2FA, digitar a senha em outro dispositivo **não** desloca a sessão vigente: o servidor guarda apenas uma pré-sessão curta para pedir o código.

A sessão anterior só é substituída ao concluir o segundo fator:

- com o código de 6 dígitos do app de autenticação;
- ou com um código de backup de uso único.

Cada código de backup serve uma vez. O consumo do código e a sessão nova são salvos juntos: se a criação da sessão falhar, o código não é queimado e pode ser reutilizado.

## Encerrar sessão

- **Sair** invalida a sessão no servidor além de apagar o cookie do navegador. Um cookie copiado antes da saída não funciona depois.
- Sair de um dispositivo deslocado não encerra a sessão vigente da conta: só limpa o cookie local daquele navegador.
- A saída condicional só apaga a sessão se o cookie coincidir com a sessão vigente na conta.
- O link **Sair** usa `GET /logout`, como antes. O cookie `SameSite=Lax` não é enviado em requisições de terceiros como `<img>`, então outro site não pode invalidar a sessão no servidor com um sub-recurso; uma navegação de nível superior a partir de outro site ainda pode levar a `/login` e encerrar a sessão (sem expor dados), e a pessoa pode entrar de novo quando quiser.
- Se o banco de dados não responder ao invalidar a sessão no servidor, o navegador apaga o cookie mesmo assim; o hash da sessão permanece até o próximo login da conta ou até o cookie expirar (12 h).

## Dispositivo perdido ou alteração de senha

- Se um dispositivo for perdido, entrar por outro desloca a sessão do dispositivo perdido assim que a conta concluir o login.
- Se houver suspeita de que outra pessoa conhece a senha, alterá-la encerra todas as sessões e cookies da conta; é preciso entrar de novo com a senha nova.
- A administração pode encerrar a sessão de uma conta sem esperar que a pessoa a use: ao atribuir uma senha, ao reiniciar seu 2FA (pela administração ou pelo console da plataforma), ao desativar a conta ou, na plataforma, ao devolver um administrador ativo ao estado pendente com um convite novo.

| Ação | Sessão ativa |
|---|---|
| Alterar a própria senha | Encerra |
| Administração atribui uma senha | Encerra |
| Administração ou console da plataforma reinicia o 2FA | Encerra; é preciso entrar de novo e reconfigurar o 2FA |
| Desativar a conta | Encerra |
| Regenerar o convite de um administrador ativo (fica pendente) | Encerra; também perde o 2FA |
| Editar perfil, contatos, torre ou apartamento | Continua |
| Alterar idioma, câmera, tema ou modo developer | Continua |
| Ativar ou desativar o próprio 2FA, ou regenerar códigos de backup | Continua |

## Implantação e reversão

- Ao implantar esta mudança, sessões abertas antes pedem para entrar de novo.
- O dado novo é a coluna `users.sesion_hash` (nullable, só o hash do identificador de sessão). Não muda o vencimento de 12 horas, o 2FA, os papéis nem os cookies de condomínio.
- Para reverter, reverta a mudança de código: a coluna nullable fica sem efeito e não há dados para apagar nem migração para desfazer. Uma reversão de emergência deixa de aplicar a sessão única; cookies emitidos antes da implantação poderiam voltar a valer por até 12 horas com o código anterior.

## Documentos relacionados

- [Contas e convites](https://github.com/mapacho314/VIE/wiki/cuentas-pt) (wiki)
- [2FA para administração e plataforma](2fa-admin-pt.md)
- [Política de PII](pii-pt.md)
