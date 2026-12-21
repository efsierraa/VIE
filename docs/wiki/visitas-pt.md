**Idioma / Language:** [Español](visitas) | [English](visitas-en) | Português | [Français](visitas-fr)

# Visitas QR

Módulo de controle de visitantes: o morador gera um passe de uso único, a portaria o valida e a administração supervisiona o histórico. O papel do visitante só classifica a visita; não concede permissões nem muda o fluxo do passe.

## Fluxo

```mermaid
sequenceDiagram
  participant R as Morador
  participant V as Visitante
  participant G as Guarda
  participant A as Administração
  R->>R: Cria a visita e escolhe a vigência
  R-->>V: Compartilha o passe por WhatsApp (QR ou código de barras e código curto)
  V->>G: Chega à portaria
  G->>G: Escaneia com leitor USB ou câmera, ou digita o código curto (Entrada)
  G->>G: Segunda leitura no modo Saída (opcional)
  A->>A: Supervisiona e filtra em /admin/historial
```

## Estados

| Estado | Significado | Como chega | O que se pode fazer |
|---|---|---|---|
| `pendiente` | Passe emitido, ainda sem entrada. | Ao criar a visita. | Entrar antes de `expires_at`; cancelar; reemitir ou mostrar de novo o passe; editar se for manual e tiver menos de 1 hora. |
| `dentro` | O visitante entrou. | Entrada registrada. | Marcar saída; mostrar de novo ou reemitir o passe; editar se for manual e tiver menos de 1 hora. |
| `finalizada` | A visita terminou. | Saída marcada ou saída automática ao vencer. | Apenas consultar; fica congelada. |
| `cancelada` | A visita não foi usada. | Cancelamento de uma visita `pendiente`. | Apenas consultar; fica congelada. |

Uma visita `dentro` cujo passe vence passa para `finalizada` automaticamente, com hora de saída igual à expiração e a observação «salida automática». Os estados terminais (`finalizada` e `cancelada`) são purgados aos 12 meses; `pendiente` e `dentro` não são purgados.

## Criar e compartilhar o passe

O morador cria a visita em `/residente` com estes requisitos:

- Nomes e sobrenomes do visitante separados, assunto e **celular do visitante obrigatório**: deve ser um móvel com WhatsApp, porque é o canal do passe.
- Papel do visitante: Visitante, Amigo ou familiar, Entregador ou mensageiro, Trabalhador ou técnico, Serviço doméstico, Fornecedor, Saúde ou cuidador, Passeador de animais ou **Outro**. Com «Outro» o campo **Especifique o papel** é obrigatório, aceita até 60 caracteres e é guardado como detalhe.
- Identificação opcional: tipo de documento e número. Na nova visita do morador o número pode ficar como referência manual (`manual`) sem pedir código nem foto. Ver [Documentos de identidade](documentos-de-identidad-pt).
- Vigência: 1, 2, 4, 8, 12 ou 24 horas; visitas estendidas de 2, 7, 15 ou 30 dias para família de visita ou reformas.

O passe é compartilhado por WhatsApp com imagem e texto, e inclui um **código curto de 6 caracteres** e um QR ou código de barras conforme o formato do condomínio. O passe pode ser mostrado de novo enquanto a visita estiver `pendiente` (vigente) ou `dentro`; uma visita `pendiente` vencida responde «Pase expirado».

### Formato do código

- O **código de barras** Code128 é o padrão. Leva `CODIGO-TIMESTAMP` e é uma alternativa válida para digitar ou escanear.
- Apenas a **administração do condomínio** pode escolher entre **código de barras** e **QR** em **Meu perfil** (`/cuenta`). O QR leva um token assinado com HMAC. O formato é guardado no condomínio e se aplica a todos os passes que são criados, reemitidos, compartilhados ou baixados, independentemente do papel.
- Os visores da portaria aceitam sempre os dois formatos, independentemente da configuração atual: QR com a câmera e código de barras com leitor USB ou câmera.

## Registrar entrada e saída

Em `/guarda` o guarda escolhe o modo **Entrada** ou **Saída** e usa o leitor USB (padrão), a câmera ou o código curto digitado.

- **Pendente + entrada:** passa para `dentro` e guarda a hora e o guarda da entrada. Se o passe já venceu, responde «Pase expirado». Se se tentar saída antes de entrar: «El visitante aún no ha ingresado».
- **Dentro + saída:** passa para `finalizada`, guarda a hora e o guarda da saída e mostra a duração. Se se tentar uma nova entrada: «El visitante ya ingresó; usa el modo salida».
- **Finalizada ou cancelada:** a leitura é rejeitada («Visita ya finalizada» ou «Visita cancelada»).
- **Leitor USB:** lê passes de visita e reclamações de encomenda; reconhece código curto, código de barras com marca de tempo e o token QR. Se a câmera estiver aberta, ela para ao receber a leitura.
- **Câmera:** ao ler um código válido, ela fecha e o resultado fica visível. Se o servidor rejeitar o código (4xx), a câmera fecha e o erro fica visível; apenas uma falha de rede ou do servidor (5xx) a deixa aberta para tentar de novo.

As visitas ativas (`pendiente` e `dentro`) são consultadas em `/guarda` com busca e paginação.

## Entrada manual na portaria

O guarda registra entradas manuais em `/guarda`:

- Nomes e sobrenomes, assunto, celular do visitante obrigatório (móvel com WhatsApp), papel do visitante e torre e apartamento de destino.
- Identificação com tipo de documento. Sem código legível do documento, a foto de suporte é obrigatória; o número digitado sozinho não basta. A conferência com assinatura se aplica a evidências capturadas na portaria ou na administração.
- O guarda pode editar suas próprias entradas manuais enquanto estiverem `pendiente` ou `dentro` e dentro da primeira hora. Uma visita manual com saída registrada ou cancelada fica congelada e não pode ser editada.
- Em visitas históricas sem celular, o número continua consultável e pode ser completado ao editar uma visita ativa.

## Administração e histórico

Em `/admin/historial` → **Entradas**, a administração filtra por data, estado, texto ou torre e exporta para Excel. Pode:

- Reemitir o passe de visitas `pendiente` ou `dentro` com envio por WhatsApp e download a partir de um único cartão.
- Editar entradas manuais com as mesmas regras de identidade; o controle de edições registra o que mudou, quem e quando.
- Consultar o papel legível do visitante em tabelas e Excel.

Os formulários, passes, filtros e exportação de visitas usam os rótulos configurados para torre e apartamento. Se o condomínio não usa torre, os formulários ocultam o campo de torre e as visitas novas são registradas apenas com apartamento; as visitas históricas conservam e mostram sua torre quando existe. Ver [`docs/configuracion-conjunto.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto.md).

Detalhes técnicos para desenvolvimento: [`docs/roles-visitante.md`](https://github.com/efsierraa/VIE/blob/main/docs/roles-visitante.md), [`docs/codigos-generados.md`](https://github.com/efsierraa/VIE/blob/main/docs/codigos-generados.md) e [`docs/escaneo-barras.md`](https://github.com/efsierraa/VIE/blob/main/docs/escaneo-barras.md).
