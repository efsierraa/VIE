**Idioma / Language:** [Español](visitas) | [English](visitas-en) | Português | [Français](visitas-fr)

# Visitas QR

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

Módulo de controle de visitantes: o morador gera um passe de uso único, a portaria o valida e a administração supervisiona o histórico. O papel do visitante só classifica a visita; não concede permissões nem muda o fluxo do passe.

## Fluxo

```mermaid
sequenceDiagram
  participant R as Morador
  participant V as Visitante
  participant G as Guarda
  participant A as Administração
  R->>R: Cria a visita e escolhe a vigência
  R-->>V: Compartilha o passe por WhatsApp (navegador) ou recebe o passe por e-mail SMTP
  V->>G: Chega à portaria
  G->>G: Escaneia com leitor USB ou câmera, ou digita o código curto (Entrada)
  G->>G: Segunda leitura no modo Saída (opcional)
  A->>A: Supervisiona e filtra em /admin/historial
```

![Passe de visita pronto com QR ou código de barras, código curto, vigência e ações para compartilhar ou reenviar.](residente-pase-pt.webp)

*Exemplo do app: Passe de visita pronto com QR ou código de barras, código curto, vigência e ações para compartilhar ou reenviar.*

## Estados

| Estado | Significado | Como chega | O que se pode fazer |
|---|---|---|---|
| `pendiente` | Passe emitido, ainda sem entrada. | Ao criar a visita. | Entrar antes de `expires_at`; cancelar; reemitir ou mostrar de novo o passe; editar se for manual e tiver menos de 1 hora. |
| `vencida` (efetivo) | Passe emitido que venceu sem que o visitante entrasse. | Derivado quando `status` é `pendiente` e `expires_at <= agora`; não é guardado no banco. | Apenas consultar; não se pode usar o passe, cancelar, reenviar, corrigir contato nem editar. |
| `dentro` | O visitante entrou. | Entrada registrada. | Marcar saída; mostrar de novo ou reemitir o passe; editar se for manual e tiver menos de 1 hora. |
| `finalizada` | A visita terminou. | Saída marcada ou saída automática ao vencer. | Apenas consultar; fica congelada. |
| `cancelada` | A visita não foi usada. | Cancelamento de uma visita `pendiente`. | Apenas consultar; fica congelada. |

Uma visita `dentro` cujo passe vence passa para `finalizada` automaticamente, com hora de saída igual à expiração e a observação «salida automática». Os estados terminais (`finalizada` e `cancelada`) e as visitas `pendiente` vencidas (12 meses após o vencimento) são purgados aos 12 meses; as `pendiente` vigentes e `dentro` não são purgadas. Uma visita `pendiente` vencida mostra o estado efetivo `vencida` no morador e no histórico, e a administração pode filtrar por `vencida`; a leitura na portaria responde «Pase expirado».

![Lista Minhas visitas com uma visita pendente vigente e uma visita vencida; a vencida não oferece ações.](residente-visitas-pt.webp)

*Exemplo do app: Lista Minhas visitas com uma visita pendente vigente e uma visita vencida; a vencida não oferece ações.*

![Resultado da leitura de um passe: o app confirma a entrada do visitante e o destino.](guarda-visita-resultado-pt.webp)

*Exemplo do app: Resultado da leitura de um passe: o app confirma a entrada do visitante e o destino.*

## Criar e compartilhar o passe

O morador cria a visita em `/residente` com estes requisitos:

- Nomes e sobrenomes do visitante separados, assunto, papel do visitante e contato: celular móvel com WhatsApp ou **e-mail válido**. Quando o morador escolhe **Entregador ou mensageiro**, a tela marca os dois campos como **Opcional** e ajusta as ajudas; os dois podem ficar vazios para baixar a imagem e enviar pelo chat do app de entrega (como Rappi). Nos demais papéis e nas entradas manuais presenciais da portaria continua obrigatório ao menos um celular com WhatsApp ou um e-mail.
- Papel do visitante: Visitante, Amigo ou familiar, Entregador ou mensageiro, Trabalhador ou técnico, Serviço doméstico, Fornecedor, Saúde ou cuidador, Passeador de animais ou **Outro**. Com «Outro» o campo **Especifique o papel** é obrigatório, aceita até 60 caracteres e é guardado como detalhe. **Corrigir contato** segue a mesma regra e mostra a ajuda e a marca **Opcional** conforme o papel guardado da visita.
- Identificação opcional: tipo de documento e número. Na nova visita do morador o número pode ficar como referência manual (`manual`) sem pedir código nem foto. Ver [Documentos de identidade](documentos-de-identidad-pt).
- Vigência: 1, 2, 4, 8, 12 ou 24 horas (ao escolher **Entregador ou mensageiro** sem alterar o seletor, a tela sugere `2` horas); visitas estendidas de 2, 7, 15 ou 30 dias para família de visita ou reformas.
- E-mail do visitante: opcional, guardado **cifrado como PII** junto com seu hash. O morador dono o vê e o corrige em suas visitas ativas; o vigilante ou a administração conforme as regras de edição de entradas manuais.

O passe inclui um **código curto de 6 caracteres**, um QR ou código de barras conforme o formato do condomínio e uma imagem PNG com legenda mínima sem PII (`Código`, `Destino` e `Válido até` no fuso horário do condomínio). Pode ser visto ou baixado enquanto a visita estiver `pendiente` (vigente) ou `dentro`; uma visita `pendiente` vencida aparece como `vencida` e responde «Pase expirado».

**Download, compartilhamento e e-mail são canais distintos.** O botão principal **Baixar imagem** baixa o PNG de `GET /api/visits/{uuid}/pass/imagen` (sem cache e com limite de taxa); no iPhone abre o menu nativo do arquivo sem texto para escolher «Salvar imagem» direto em Fotos e anexar em apps de entrega. **Compartilhar passe** abre o menu de compartilhamento do navegador com imagem e texto para qualquer app; **Copiar código** copia o código curto para a área de transferência. O e-mail é enviado pelo servidor via SMTP: ao criar a visita ou a entrada manual, se houver e-mail guardado e o canal de e-mail estiver ativo, o passe é enfileirado em segundo plano após guardar a visita; uma falha SMTP não bloqueia nem reverte o registro. **Reenviar por e-mail** na ficha repete o envio apenas ao e-mail guardado.

O e-mail do passe leva texto simples e HTML com a imagem PNG inline do QR ou código de barras, nome do visitante, condomínio, destino, papel, código curto, vigência no fuso horário efetivo do condomínio e instruções conforme a visita esteja pendente ou já tenha entrado. Não inclui documento nem foto.

### Estado do e-mail

| Estado | Significado |
|---|---|
| `programado` | Enfileirado para envio em segundo plano; não confirma entrega. |
| `desactivado` | O interruptor de e-mail do condomínio ou o mestre da plataforma está desligado. |
| `sin_configurar` | O canal está ligado mas faltam credenciais SMTP. |
| `sin_contacto` | A visita não tem e-mail guardado. |
| `limitado` | Ao criar a visita foi atingido o limite de envios; o e-mail não foi enfileirado. |

![Cartão do passe de visita na portaria com código, status do e-mail e ações para compartilhar, reenviar ou baixar.](guarda-pase-pt.webp)

*Exemplo do app: Cartão do passe de visita na portaria com código, status do e-mail e ações para compartilhar, reenviar ou baixar.*

### Reenvio por e-mail e limites

- O morador dono, o vigilante e a administração do condomínio podem reenviar o passe de uma visita `pendiente` (vigente) ou `dentro` pela ficha do passe. O servidor envia **somente ao e-mail guardado**; não aceita outro endereço na solicitação.
- O vigilante não vê o endereço de uma visita criada por morador: vê se há e-mail e o estado do aviso, e pode reenviar ao valor guardado. Vê-o na sua entrada manual editável dentro da primeira hora. A administração vê e reenvia ao e-mail guardado, mas não altera o e-mail de uma visita criada por morador: isso só o dono faz com **Corrigir contato**. Em entradas manuais valem as regras de edição do vigilante e da administração.
- Uma visita cancelada, vencida ou já encerrada não é reenviada. Se o canal estiver desligado ou sem configuração, o reenvio responde erro claro.
- Os limites vivem na memória do processo: 10 envios a cada 10 minutos por rota e IP, 20 a cada 10 minutos por conta, 120 a cada 10 minutos por condomínio, no máximo 3 envios por hora por visita contando o automático e espera de 60 segundos entre envios da mesma visita. Se o cupo encher ao criar, a visita é guardada e o aviso fica `limitado`; num reenvio explícito responde `429` com `Retry-After`.
- Não há nova tentativa automática se o processo reiniciar, e os cupos reiniciam com ele; o reenvio manual continua disponível. Os cupos não são compartilhados entre instâncias: escalar para várias instâncias exige um armazenamento compartilhado.

![Passe reemitido do histórico de administração com código, link de WhatsApp, download e reenvio por e-mail.](admin-pase-pt.webp)

*Exemplo do app: Passe reemitido do histórico de administração com código, link de WhatsApp, download e reenvio por e-mail.*

### Formato do código

- O **código de barras** Code128 é o padrão. Leva `CODIGO-TIMESTAMP` e é uma alternativa válida para digitar ou escanear.
- Apenas a **administração do condomínio** pode escolher entre **código de barras** e **QR** em **Meu perfil** (`/cuenta`). O QR leva um token assinado com HMAC. O formato é guardado no condomínio e se aplica a todos os passes que são criados, reemitidos, compartilhados ou baixados, independentemente do papel.
- Os visores da portaria aceitam sempre os dois formatos, independentemente da configuração atual: QR com a câmera e código de barras com leitor USB ou câmera.

![Passe de visita pronto com QR ou código de barras, código curto, vigência e ações para compartilhar ou reenviar.](residente-pase-pt.webp)

*Exemplo do app: Passe de visita pronto com QR ou código de barras, código curto, vigência e ações para compartilhar ou reenviar.*

![Tela Meu perfil com dados, contatos, formato dos códigos do condomínio, 2FA e troca de senha.](cuenta-pt.webp)

*Exemplo do app: Tela Meu perfil com dados, contatos, formato dos códigos do condomínio, 2FA e troca de senha.*

![Tela /residente com o formulário Nova visita e o papel Entregador ou mensageiro selecionado; Celular e E-mail aparecem marcados como Opcional.](residente-pt.webp)

*Exemplo do app: Tela /residente com o formulário Nova visita e o papel Entregador ou mensageiro selecionado; Celular e E-mail aparecem marcados como Opcional.*

![Passe de visita pronto com QR ou código de barras, código curto, vigência e ações para compartilhar ou reenviar.](residente-pase-pt.webp)

*Exemplo do app: Passe de visita pronto com QR ou código de barras, código curto, vigência e ações para compartilhar ou reenviar.*

## Registrar entrada e saída

Em `/guarda` o guarda escolhe o modo **Entrada** ou **Saída** e usa o leitor USB (padrão), a câmera ou o código curto digitado.

- **Pendente + entrada:** passa para `dentro` e guarda a hora e o guarda da entrada. Se o passe já venceu, responde «Pase expirado». Se se tentar saída antes de entrar: «El visitante aún no ha ingresado».
- **Dentro + saída:** passa para `finalizada`, guarda a hora e o guarda da saída e mostra a duração. Se se tentar uma nova entrada: «El visitante ya ingresó; usa el modo salida».
- **Finalizada ou cancelada:** a leitura é rejeitada («Visita ya finalizada» ou «Visita cancelada»).
- **Leitor USB:** lê passes de visita e reclamações de encomenda; reconhece código curto, código de barras com marca de tempo e o token QR. Se a câmera estiver aberta, ela para ao receber a leitura.
- **Câmera:** ao ler um código válido, ela fecha e o resultado fica visível. Se o servidor rejeitar o código (4xx), a câmera fecha e o erro fica visível; apenas uma falha de rede ou do servidor (5xx) a deixa aberta para tentar de novo.

As visitas ativas (`pendiente` e `dentro`) são consultadas em `/guarda` com busca e paginação. A lista mostra o total de resultados, «Página X de Y» e salto direto, e volta para a sua seção ao mudar de página.

![Tela /guarda para ler passes de visita com leitor USB ou câmera, escolher Entrada ou Saída e ver visitas ativas.](guarda-visitas-pt.webp)

*Exemplo do app: Tela /guarda para ler passes de visita com leitor USB ou câmera, escolher Entrada ou Saída e ver visitas ativas.*

![Resultado da leitura de um passe: o app confirma a entrada do visitante e o destino.](guarda-visita-resultado-pt.webp)

*Exemplo do app: Resultado da leitura de um passe: o app confirma a entrada do visitante e o destino.*

## Entrada manual na portaria

O guarda registra entradas manuais em `/guarda`:

- Nomes e sobrenomes, assunto, **ao menos um contato válido** (celular móvel com WhatsApp ou e-mail), papel do visitante e torre e apartamento de destino. O e-mail é opcional se houver móvel com WhatsApp; o celular é opcional se houver e-mail.
- Identificação com tipo de documento. Sem código legível do documento, a foto de suporte é obrigatória; o número digitado sozinho não basta. A conferência com assinatura se aplica a evidências capturadas na portaria ou na administração. A evidência documental obrigatória da entrada manual não muda.
- Se houver e-mail e o canal estiver ativo, ao registrar a entrada o envio do passe por e-mail é enfileirado em segundo plano; o vigilante vê o estado do aviso.
- O vigilante pode editar suas próprias entradas manuais enquanto estiverem `pendiente` ou `dentro` e dentro da primeira hora, incluindo o e-mail do visitante; vê o endereço nessa ficha editável. Uma visita manual com saída registrada ou cancelada fica congelada e não pode ser editada.
- Em visitas históricas sem celular, o número continua consultável e o contato anterior é preservado; ao editar uma visita ativa, mantém-se um celular legado que não mude e o contato pode ser completado.

![Formulário de entrada manual na portaria com dados do visitante, contato, papel, destino e documento.](guarda-ingreso-manual-pt.webp)

*Exemplo do app: Formulário de entrada manual na portaria com dados do visitante, contato, papel, destino e documento.*

![Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.](documento-campo-pt.webp)

*Exemplo do app: Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.*

## Administração e histórico

As listas de **Entradas** e **Controle de edições** mostram o total de resultados, «Página X de Y» e salto direto; ao mudar de página preservam os filtros e voltam para a sua seção.

Em `/admin/historial` → **Entradas**, a administração filtra por data, estado, texto ou torre e exporta para Excel. Pode:

- Reemitir ou mostrar o passe de visitas `pendiente` ou `dentro` e compartilhá-lo por WhatsApp, baixá-lo ou reenviá-lo por e-mail ao contato guardado a partir de um único cartão.
- Editar entradas manuais com as mesmas regras de identidade; o controle de edições registra o que mudou, quem e quando, com «e-mail atualizado» ou «e-mail excluído» sem guardar o endereço.
- Ver e reenviar o e-mail de visitas ativas; a administração não altera o e-mail de uma visita criada por morador, que só o dono corrige.
- Consultar o papel legível do visitante em tabelas e Excel.

Os formulários, passes, filtros e exportação de visitas usam os rótulos configurados para torre e apartamento. Se o condomínio não usa torre, os formulários ocultam o campo de torre e as visitas novas são registradas apenas com apartamento; as visitas históricas conservam e mostram sua torre quando existe. Ver [`docs/configuracion-conjunto-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/configuracion-conjunto-pt.md).

Detalhes técnicos para desenvolvimento: [`docs/roles-visitante-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/roles-visitante-pt.md), [`docs/codigos-generados-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/codigos-generados-pt.md), [`docs/escaneo-barras.md`](https://github.com/mapacho314/VIE/blob/main/docs/escaneo-barras.md) e [`docs/integraciones.md`](https://github.com/mapacho314/VIE/blob/main/docs/integraciones.md).

![Histórico da administração com seletor de Entradas, Encomendas e Piscina com as três seções ativas, filtros e exportação para Excel.](admin-historial-pt.webp)

*Exemplo do app: Histórico da administração com seletor de Entradas, Encomendas e Piscina com as três seções ativas, filtros e exportação para Excel.*

![Passe reemitido do histórico de administração com código, link de WhatsApp, download e reenvio por e-mail.](admin-pase-pt.webp)

*Exemplo do app: Passe reemitido do histórico de administração com código, link de WhatsApp, download e reenvio por e-mail.*
