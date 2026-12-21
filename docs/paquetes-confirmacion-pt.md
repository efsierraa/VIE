# Pacotes: confirmação de recebimento

[Español](paquetes-confirmacion.md) | [English](paquetes-confirmacion-en.md) | Português | [Français](paquetes-confirmacion-fr.md)

Fluxo de estados de um pacote: `en_porteria` → `entregado` → `confirmado`
(ou `disputa`, resolvida entre duas partes, ou `cancelado` na portaria).

## Regra de autoconfirmação (30 dias)

- Quando o guarda marca um pacote como **entregue**, o residente deve
  **confirmar o recebimento** no app.
- Se o residente não confirmar nem contestar em **30 dias**, o pacote se
  **confirma automaticamente**: `status = confirmado`, `confirmed_at` = momento
  da autoconfirmação.
- Aplica-se só a pacotes no estado `entregado`: os pacotes em `disputa`,
  `en_porteria` e `cancelado` nunca se autoconfirmam.
- Constante: `DIAS_AUTOCONFIRMACION` em `app/models.py`.

## Quando roda

Ao iniciar o app (lifespan, junto com as demais varreduras automáticas de
`app/main.py`).

## Lembrete em tempo real (residente)

- O banner de `/residente` é **calculado ao carregar a página** com o que há
  hoje no banco de dados (`texto_recordatorio_paquetes` em `app/routers/api.py`):
  quantos pacotes `entregado` sem confirmar o residente tem e **quantos dias
  restam** para a autoconfirmação (segundo a entrega mais antiga).
- Não há horários nem tabela de avisos: se entrar hoje, vê o estado de hoje.
- O residente pode **fechá-lo com o ✕** no canto superior direito, mas o
  fechamento é **momentâneo**: enquanto houver pacotes sem confirmar, o aviso
  volta a cada carregamento da página (F5) e desaparece só quando não restam
  pacotes para confirmar.

## Inspeção pela administração

- **Dashboard admin**: cartão "**entregues sem confirmação**" com link direto
  para o filtro do histórico.
- **Histórico admin**: filtro `Estado = entregado` (`/admin/historial?tipo=paquetes&estado=entregado`);
  cada linha mostra "**hace N días sin confirmar (auto a 30)**".
- A exportação para Excel usa os mesmos filtros, então o relatório de
  "entregues sem confirmação" pode ser baixado no mesmo filtro.

## Método de entrega e disputas

Nem todas as entregas têm o mesmo peso numa disputa. Se um pacote de residente
registrado foi entregue após escanear seu QR assinado (`metodo_entrega = qr` e
`tercero = false`), essa evidência isenta o porteiro. Se foi entregue com o código
curto (`codigo`) ou localizando um não registrado por código, nome, destino, guia,
celular ou descrição e confirmando com o documento de identidade (`busqueda`),
incluído o QR de um pacote registrado manualmente, são alternativas: não provam
que o residente apresentou seu QR e não isentam o porteiro. As entregas anteriores
ao registro do método (`NULL`) são mostradas como **Sin método registrado** e
também não têm isenção documentada.

A regra completa do QR e de quem pode emiti-lo está em
[entrega-qr-pt.md](entrega-qr-pt.md).

A entrega por QR mantém a confirmação simples. Qualquer outra via abre o
diálogo **Entrega sem QR** antes de registrar; se o guarda cancelar, o pacote
continua na portaria e nada é enviado.

Numa disputa de um pacote de não registrado, a evidência de quem retirou é o
documento recebido: código (PDF417/QR/MRZ) ou uma **foto de suporte** cifrada (12 meses,
visível só para guarda e administração) se não houver código legível; o número digitado
sozinho não basta. Guarda e administração podem **conferir de novo** o documento de
código com a assinatura guardada; cada tentativa fica em `package_document_checks` e o
resultado é visto na ficha e no Excel. A foto não tem conferência automática por código.
As disputas abertas de qualquer data são listadas em `/guarda/paquetes` → **Disputas
abiertas**. Detalhe em
[documentos-identidad.md](documentos-identidad.md#cotejo-posterior-y-disputas).

## Relação com outras regras

- A **foto** do pacote entregue é apagada 30 dias após a entrega
  (`DIAS_FOTO_ENTREGADA`); a autoconfirmação não a acelera nem a evita.
- Uma **disputa** interrompe o relógio: sai do estado `entregado` e só volta
  a `confirmado` quando ambas as partes (portaria e residente) resolvem.
