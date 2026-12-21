**Idioma / Language:** [Español](guarda) | [English](guarda-en) | Português | [Français](guarda-fr)

# Guarda

A conta de guarda trabalha na portaria de um condomínio. Tem duas telas principais: `/guarda` para visitas e `/guarda/paquetes` para encomendas. A conta do papel `piscina` usa `/piscina` (ver [Piscina](piscina-pt)).

## Portaria: visitas

- **Escanear passe:** em `/guarda` escolha o modo **Entrada** ou **Saída**, escaneie o código com o leitor USB (padrão) ou com a câmera, ou digite o código curto de 6 caracteres. O servidor registra a entrada ou a saída.
- **Leitor USB:** funciona com leitores que emulam teclado. A leitura é processada mesmo quando o foco não está no campo. Se a câmera estiver aberta, ela para ao receber a leitura.
- **Câmera:** lê QR e códigos de barras. Se o servidor rejeitar o código (4xx), a câmera fecha e o erro fica visível; se falhar a rede ou houver um 5xx, você pode tentar de novo com a câmera aberta.
- **Entrada manual:** registra quem não traz passe. Pede nomes e sobrenomes separados, assunto, celular do visitante (móvel com WhatsApp, obrigatório), papel do visitante e, se houver, identificação. Se o documento não tiver código legível, a foto de suporte é obrigatória.
- **Visitas ativas:** consulta quem está dentro e vigente, com busca e paginação.
- **Editar entrada manual:** você pode corrigir suas próprias entradas manuais enquanto estiverem `pendiente` ou `dentro`, durante os primeiros 60 minutos. Uma visita manual com saída registrada ou cancelada fica congelada.
- **Fechamento automático:** se ninguém marcar a saída, a visita `dentro` passa para `finalizada` quando o passe vence e fica com a observação «salida automática».

Os detalhes do passe, os estados e os papéis do visitante estão em [Visitas](visitas-pt).

## Portaria: encomendas

- **Escanear código:** o cartão inicial tem o seletor **Guia da encomenda** ou **Código de entrega**. Em **Guia da encomenda**, a leitura deixa visíveis **Registrar encomenda** e **Entregar encomenda**; o botão **Continuar** só aparece quando é preciso avançar. Uma guia com mais de 40 caracteres é rejeitada.
- **Registrar encomenda:** adicione a foto e atribua ao morador buscando por nome ou por torre e apartamento juntos (`T4 1005`, `4 1005`, `4-1005` ou `T4.1005`). Sem guia você também pode registrar a encomenda.
- **Destinatário não cadastrado:** marque «O destinatário NÃO está cadastrado», digite nomes e sobrenomes, celular obrigatório (móvel com WhatsApp), torre e apartamento, e tire a foto. Não se pede documento no registro. A encomenda nasce com código de reclamação (QR ou código de barras conforme o formato do condomínio) e código curto.
- **Entregar encomenda:** escaneie o QR ou o código de reclamação em **Código de entrega**, ou busque a encomenda por código curto, nome, torre e apartamento, guia, celular ou descrição. **Ver foto** mostra a imagem antes de entregar; toque em **Marcar como entregue**.
- **Entrega segura:** somente o QR assinado de uma encomenda de morador cadastrado é registrado como `qr` e exoneraria o vigilante em uma disputa. As demais vias abrem o diálogo **Entrega sem QR** e pedem confirmação explícita; «Não aceito» é a opção inicial.
- **Disputas abertas:** aparecem as de qualquer data. Você pode conferir de novo o documento de quem reclamou uma encomenda de não cadastrado com a evidência guardada.
- **Pendentes e entregues:** as listas do dia incluem as encomendas na portaria e as entregues.

O fluxo completo, os estados e os métodos de entrega estão em [Encomendas](paquetes-pt). A captura de documentos está em [Documentos de identidade](documentos-de-identidad-pt).

## Perfil e apoio

- Em **Meu perfil** (`/cuenta`) estão seus dados, contatos, alteração de senha e verificação em duas etapas (opcional para guarda).
- O formato dos códigos do condomínio é escolhido apenas pela administração e se aplica a todos os papéis; o guarda vê sempre o formato efetivo e pode escanear qualquer um dos dois.
- Para relatar um erro do aplicativo, use [Suporte](soporte-pt). Se o aplicativo falhar, registre cada encomenda recebida no modelo CSV de contingência e entregue-o à administração quando o serviço voltar. O modelo e as instruções estão em [`docs/contingencia-paquetes-csv.md`](https://github.com/efsierraa/VIE/blob/main/docs/contingencia-paquetes-csv.md) e o resumo do fluxo em [Encomendas](paquetes-pt#recebimento-durante-uma-queda-csv). Não marque encomendas como entregues ou devolvidas no CSV: anote o recebimento e complete a entrega ou o cancelamento na portaria quando o aplicativo voltar.

## Configuração de torre e rótulos

Os formulários e tabelas da portaria usam os rótulos configurados pela administração para torre e apartamento. Se o condomínio não usa torre, o campo de torre não aparece nos formulários nem nos filtros; os registros históricos que conservam torre continuam mostrando-a em tabelas, passes e resultados. Ao digitar um destino ou buscar um morador, use o rótulo configurado. Ver [`docs/configuracion-conjunto.md`](https://github.com/efsierraa/VIE/blob/main/docs/configuracion-conjunto.md).
