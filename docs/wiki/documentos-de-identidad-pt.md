**Idioma / Language:** [Español](documentos-de-identidad) | [English](documentos-de-identidad-en) | Português | [Français](documentos-de-identidad-fr)

# Documentos de identidade

**Exemplos do app:** cada funcionalidade descrita inclui capturas reais do app neste idioma; o assistente de suporte pode devolvê-las em suas respostas.

Os campos que pedem identificação —entrada manual e edição de visitas em `/guarda`, nova visita em `/residente`, edição em `/admin/historial` e reclamação de uma encomenda de não cadastrado em `/guarda/paquetes`— aceitam os tipos de documento do país do condomínio. A lista inicial habilita Colômbia (`CO`), México (`MX`), Estados Unidos (`US`), Canadá (`CA`) e Brasil (`BR`).

| Tipo | Código | Número | Como é recebido |
|---|---|---|---|
| Cédula de cidadania (padrão) | `CC` | 3 a 10 dígitos. | Pelo **PDF417** da cédula amarela ou pelo **QR** da cédula digital; se não houver código legível, foto de suporte. |
| Cédula de estrangeiro | `CE` | 3 a 15 letras ou dígitos. | Pelo **QR** da cédula de estrangeiro (guardado como evidência) e depois se escreve o número; se não houver código, foto de suporte. |
| Passaporte | `PAS` | 4 a 20 letras ou dígitos. | O número é digitado e tira-se uma **foto de suporte** da página de dados. O chip NFC não é lido a partir de um navegador web. |

O México (`MX`) usa estes tipos, todos com número manual e foto de suporte (sem leitor de código na interface):

| Tipo | Código | Número | Como é recebido |
|---|---|---|---|
| Credencial para votar (padrão) | `INE` | 10 a 20 letras ou dígitos. | Número manual e foto da credencial. |
| CURP | `CURP` | 18 caracteres com o formato oficial. | Número manual e foto do documento. |
| Passaporte | `PAS` | 4 a 20 letras ou dígitos. | Número manual e foto da página de dados. |

Os Estados Unidos (`US`) usam estes tipos, também com número manual e foto de suporte:

| Tipo | Código | Número | Como é recebido |
|---|---|---|---|
| Carteira de motorista (padrão) | `DL` | 4 a 20 letras ou dígitos. | Número manual e foto da carteira ou ID. |
| Identificação estadual | `ID` | 4 a 20 letras ou dígitos. | Número manual e foto da identificação. |
| Passaporte | `PAS` | 4 a 20 letras ou dígitos. | Número manual e foto da página de dados. |

O Brasil (`BR`) usa estes tipos, também com número manual e foto de comprovação:

| Tipo | Código | Número | Como é recebido |
|---|---|---|---|
| CPF (padrão) | `CPF` | 11 dígitos. | Número manual e foto do documento. |
| Registro Geral | `RG` | 5 a 14 letras ou dígitos (salvo em maiúsculas). | Número manual e foto do documento. |
| Carteira Nacional de Habilitação | `CNH` | 11 dígitos. | Número manual e foto da CNH. |
| Passaporte | `PAS` | 4 a 20 letras ou dígitos. | Número manual e foto da página de dados. |

O Canadá (`CA`) usa estes tipos, também com número manual e foto de comprovação:

| Tipo | Código | Número | Como é recebido |
|---|---|---|---|
| Carteira de motorista (padrão) | `DL` | 4 a 20 letras ou dígitos. | Número manual e foto da carteira. |
| Identidade provincial | `PID` | 4 a 20 letras ou dígitos (salvo em maiúsculas; omita hífens e espaços). | Número manual e foto da identidade provincial. |
| Passaporte | `PAS` | 4 a 20 letras ou dígitos. | Número manual e foto da página de dados. |

Os formatos provinciais variam; no Canadá não se recolhem o número de seguro social (SIN) nem as carteiras de saúde provinciais.

Se o tipo não for enviado, a API usa o tipo padrão do país (`CC` na Colômbia, `INE` no México, `DL` nos Estados Unidos, `DL` no Canadá, `CPF` no Brasil); os registros históricos conservam seu tipo e rótulo. O país decide quais tipos são oferecidos para registros novos, as regras de celular e WhatsApp, o fuso horário e os textos; os registros já guardados conservam seu tipo e seu rótulo mesmo que o país mude. No México, nos Estados Unidos, no Canadá e no Brasil os tipos atuais são manuais com foto de comprovação: a interface não mostra leitura de código para eles. Detalhes em [`docs/paises-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/paises-pt.md).

![Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.](documento-campo-pt.webp)

*Exemplo do app: Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.*

## Fluxo de recebimento

```mermaid
flowchart TD
  A[Campo de identificação] --> B{Tipo de documento}
  B -->|Cédula de cidadania ou de estrangeiro| C[Escanear código com câmera ou leitor 2D]
  B -->|Passaporte| D[Digitar número e tirar foto de suporte]
  C --> E{Qual código é?}
  E -->|PDF417 da cédula amarela| F[Lê número, nomes e sobrenomes; confere com o rótulo ou formulário e completa nomes vazios]
  E -->|QR da cédula digital ou de estrangeiro| G[Guarda assinatura HMAC do código; pede para escrever o número]
  E -->|Zona MRZ como texto| H[Valida dígitos de controle e extrai número e nomes]
  E -->|Sem código legível| I[Tirar foto de suporte obrigatória]
  F --> J[Guardar]
  G --> J
  H --> J
  D --> J
  I --> J
```

![Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.](documento-campo-pt.webp)

*Exemplo do app: Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.*

![Campo de identificação com Passaporte selecionado: pede número manual e foto da página de dados.](documento-pasaporte-pt.webp)

*Exemplo do app: Campo de identificação com Passaporte selecionado: pede número manual e foto da página de dados.*

![Diálogo de Configuração da câmera para escolher câmera, estabilização por rajada e restauração com IA.](configuracion-camara-pt.webp)

*Exemplo do app: Diálogo de Configuração da câmera para escolher câmera, estabilização por rajada e restauração com IA.*

## O que o VIE faz com cada tipo de código

- **PDF417 da cédula amarela:** a câmera ou um leitor 2D extrai número, nomes, sobrenomes e data de nascimento. Se os campos de nomes estiverem vazios, completa-os; se já tiverem nomes, confere e mostra «coinciden» ou «NO coinciden». A leitura de um PDF417 real por câmera está pendente de validação com documentos físicos. A **Estabilização por rajada** de **Configuração de câmera** também se aplica a esta câmera antes de ler PDF417, QR e códigos de barras.
- **QR da cédula digital e da cédula de estrangeiro:** o VIE **não decifra** o QR nem o valida contra a Registraduría ou a Migración Colombia. O servidor calcula um **HMAC-SHA-256** do conteúdo, guarda-o como assinatura ou evidência e não guarda o conteúdo bruto. Depois escreve-se o número que aparece no documento.
- **MRZ:** quando chega como texto, o VIE valida os dígitos de controle e extrai número e nomes; a interface não faz OCR da MRZ.
- **Passaporte:** o chip NFC (ICAO 9303) não pode ser lido a partir de um navegador web; por isso se digita o número e se tira uma foto da página de dados.

![Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.](documento-campo-pt.webp)

*Exemplo do app: Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.*

![Campo de identificação com Passaporte selecionado: pede número manual e foto da página de dados.](documento-pasaporte-pt.webp)

*Exemplo do app: Campo de identificação com Passaporte selecionado: pede número manual e foto da página de dados.*

## Foto de suporte

- É escolhida com a câmera do desktop em um diálogo com pré-visualização (`Capturar foto` entrega um JPEG do quadro), com a câmera nativa do celular no mobile (`capture="environment"`) ou com um arquivo JPEG, PNG ou WebP. No desktop o diálogo pede a câmera escolhida em **Configuração de câmera** (o diálogo existe em `/guarda`, `/guarda/paquetes`, `/admin/historial` pelo menu flutuante e `/developer`; em `/soporte` fica em um botão em linha ao lado dos controles de foto, e essa tela não tem menu flutuante nem assistente; `/admin/soporte` não tem configuração de câmera; a preferência é compartilhada neste navegador) e, se não estiver disponível, usa a automática com aviso e conserva a preferência; no celular o seletor nativo não aceita `deviceId`. É comprimida no navegador e o servidor a valida com Pillow, recodifica-a em JPEG e elimina EXIF/GPS.
- É **obrigatória** quando o documento não tem código legível; é opcional quando já se escaneou um PDF417, QR ou MRZ.
- É guardada cifrada na tabela à parte `document_evidence_photos` durante 12 meses e a veem apenas guarda e administração; o morador não a vê.

![Campo de identificação com Passaporte selecionado: pede número manual e foto da página de dados.](documento-pasaporte-pt.webp)

*Exemplo do app: Campo de identificação com Passaporte selecionado: pede número manual e foto da página de dados.*

![Formulário de entrada manual na portaria com dados do visitante, contato, papel, destino e documento.](guarda-ingreso-manual-pt.webp)

*Exemplo do app: Formulário de entrada manual na portaria com dados do visitante, contato, papel, destino e documento.*

## Quando o número digitado não basta

- Na **portaria** (entrada manual) e no **reclamo de encomenda de não cadastrado**, o número digitado à mão não é evidência suficiente: exige-se um código legível ou a foto de suporte. “Receber com código” é a opção recomendada e padrão.
- Na **nova visita do morador**, o número é opcional e é guardado como referência manual (`id_metodo=manual`) sem pedir código nem foto, porque o morador normalmente não tem o documento físico do visitante.
- Um documento digitado à mão não tem assinatura e não pode ser conferido.

![Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.](documento-campo-pt.webp)

*Exemplo do app: Campo de identificação com tipo de documento, número e opções de receber por código, foto ou número manual.*

![Campo de identificação com Passaporte selecionado: pede número manual e foto da página de dados.](documento-pasaporte-pt.webp)

*Exemplo do app: Campo de identificação com Passaporte selecionado: pede número manual e foto da página de dados.*

## Conferência posterior e disputas

Em uma disputa, a portaria ou a administração podem **conferir de novo** o documento de quem reclamou uma encomenda com a evidência guardada:

- É possível receber o documento por câmera, leitor USB 2D ou texto colado; o servidor analisa o conteúdo, compara a assinatura e registra cada tentativa no histórico append-only `package_document_checks` com quem, quando, formato e se coincidiu.
- Como o QR não traz o número em claro, a conferência pede para escrever o número do documento e o servidor o compara com o registrado antes de declarar coincidência.
- A foto de suporte não tem conferência automática por código: é revisada por uma pessoa de guarda ou administração.
- O morador vê o resultado da disputa sem o número nem a assinatura e não pode abrir a foto.
- A conferência não valida a identidade nem consulta a Registraduría ou a Migración Colombia; apenas compara a evidência com a guardada.

Detalhe técnico: [`docs/documentos-identidad-pt.md`](https://github.com/mapacho314/VIE/blob/main/docs/documentos-identidad-pt.md).

![Lista de disputas abertas na portaria com a evidência da encomenda e a ação para resolver.](guarda-disputas-pt.webp)

*Exemplo do app: Lista de disputas abertas na portaria com a evidência da encomenda e a ação para resolver.*

![Detalhe de uma disputa com dados da entrega, evidência do documento, foto, histórico e confirmação da portaria.](admin-disputa-caso-pt.webp)

*Exemplo do app: Detalhe de uma disputa com dados da entrega, evidência do documento, foto, histórico e confirmação da portaria.*
