# Configuração de câmera

[Español](configuracion-camara.md) | [English](configuracion-camara-en.md) | Português | [Français](configuracion-camara-fr.md)

Os três visores de portaria e pacotes, a câmera de documentos e o diálogo de foto no
desktop (encomenda, documento e suporte) usam a câmera do dispositivo e compartilham a
preferência de qual câmera usar.
A preferência de câmera, a de estabilização por rajada e a de restauração experimental
com IA são do dispositivo e do navegador, não da conta; `vie_camara_id` não envia nomes
de dispositivos ao servidor. As capturas de `/developer` guardam à parte a referência e
as especificações da câmera nos metadados cifrados (ver [modo-developer.md](modo-developer.md)). A estabilização se aplica aos visores e à câmera de documentos; a
restauração se aplica só aos visores. Os visores aceitam tanto códigos QR quanto códigos
de barras; o formato dos passes e retiradas gerados é escolhido em **Meu perfil** (ver
[codigos-generados-pt.md](codigos-generados-pt.md)).

| Tela | Visor | Uso |
|---|---|---|
| `/guarda` | `#reader` | Validar passes de visita e retiradas de pacote (QR ou código de barras) |
| `/guarda/paquetes` | `#reader-guia` | Ler a guia do pacote (código de barras; QR se o navegador tiver `BarcodeDetector`) |
| `/guarda/paquetes` | `#reader-pkg` | Ler a retirada de um pacote (QR ou código de barras) |

Os três visores compartilham o mesmo leitor de câmera (`EscaneoBarras`), o mesmo
processamento de imagem, o zoom e o semáforo de foco/qualidade sobre a moldura de leitura.
A **câmera de documentos** (`identificacion.js`) também usa a estabilização: com o modo
ativo monta a mesma rajada antes de `jsQR`, `BarcodeDetector` (PDF417) e ZXing. No
respaldo QR dos visores, `jsQR` decodifica o quadro estabilizado. A restauração
experimental com IA é independente: se estiver ativa, aplica-se ao quadro já estabilizado.

## Câmera

O diálogo **Configuração de câmera** (`#dialogo-config-camara`, em
`app/templates/_configuracion_camara.html`) contém:

- **Câmera para escanear**: **Automática (a que o navegador escolher)** ou uma das
  câmeras de vídeo disponíveis. Fica salva em `localStorage` com a chave `vie_camara_id`
  e contém só o `deviceId` escolhido. Em `/guarda`, `/guarda/paquetes`, `/developer` e
  `/admin/historial`, a ação **Configuração de câmera** fica no menu flutuante
  (`menu_extra`) e abre o diálogo compartilhado; `/admin/historial` mostra a câmera e a
  estabilização por rajada e oculta a restauração experimental. Em `/soporte`, a mesma
  ação é um botão secundário em linha ao lado dos controles de foto que abre o diálogo
  e mostra só a câmera (sem estabilização nem restauração); `/soporte` continua sem menu
  flutuante nem assistente. Em `/developer` a caixa de restauração experimental não
  aparece porque o laboratório a força ativa em memória, mas a estabilização continua
  disponível. `/admin/soporte` continua sem configuração de câmera porque não tem
  captura com câmera. A preferência é compartilhada neste
  navegador com a câmera de documentos e com o diálogo de foto de encomenda, documento
  e suporte (`/guarda`, `/guarda/paquetes`, `/soporte` e `/admin/historial`), e o
  laboratório `/developer` também guarda a referência e as especificações da câmera
  usada nos metadados de cada captura. No celular os visores e a câmera
  de documentos continuam usando `getUserMedia` com esta preferência; só o diálogo de foto
  no celular usa a câmera nativa (`input capture`).
- **Estabilização por rajada**: caixa desmarcada por padrão. Fica salva em `localStorage`
  com a chave `vie_estabilizacion_imagen` (`"1"` ativada, `"0"` desativada; se a chave
  não existir, está desativada). Com o modo ativo, cada tentativa de leitura dos visores
  e da câmera de documentos captura 3 quadros, estima a translação entre eles, monta a
  fusão alinhada e usa o quadro mais nítido ou a fusão se ficar mais nítida. Funciona com
  a restauração experimental com IA ativa ou desativada; se estiver ativa, a restauração
  se aplica ao quadro estabilizado. Detalhe técnico em [escaneo-barras.md](escaneo-barras.md).
- **Restauração experimental com IA**: caixa desmarcada por padrão. Fica salva em
  `localStorage` com a chave `vie_restauracion_ia` (`"1"` ativada, `"0"`
  desativada; se a chave não existir, está desativada). A preferência é do dispositivo
  e se aplica aos visores de `/guarda` e `/guarda/paquetes`. Enquanto está desativada,
  o leitor não solicita `modelo_lector_ctc_b*.json/.bin` nem
  `modelo_lector_ctc_d*.json/.bin`, não executa a rede neural e não cria votos nem
  consenso de leitura; o leitor Code128, as passadas de imagem e `mejorarCuadroGris`
  continuam disponíveis. Ao ativá-la, carrega-se a ramificação direta CTC 1D (redes B e
  D com acordo e limiar calibrado em validação) e conserva-se o consenso temporal; a
  cadeia U-Net anterior fica só para a bandeira de reversão de uma versão.
- O botão **Permitir câmera**, visível quando o navegador ainda não entrega nomes ou
  identificadores de dispositivos.
- Os botões **Cancelar** e **Salvar**.
- Uma linha de status (`role="status"`) e um aviso (`role="alert"`) para erros ou para
  uma câmera salva que não está mais disponível.

A mudança de câmera é aplicada na próxima vez que uma câmera é iniciada; não reinicia um
visor já aberto. Se não houver câmera disponível ou a enumeração falhar, **Salvar**
continua habilitado quando existe alguma caixa de preferências (restauração ou
estabilização): aplica só essas preferências e não altera `vie_camara_id`. A mudança da restauração experimental é aplicada na
próxima tentativa de respaldo do leitor, também em um visor aberto. Quando a
restauração está desativada, `/guarda` e `/guarda/paquetes` mostram a linha
`#estado-restauracion`: «Restauración experimental con IA desactivada: el lector usa solo
procesamiento de imágenes.». O formato dos códigos gerados (QR ou código de barras
com código curto e timestamp) não se configura aqui: a administração do conjunto o escolhe
em **Meu perfil** e vale para todos os papéis do conjunto.
A evidência de QA do interruptor está em
[docs/qa/restauracion-ia-178/README.md](qa/restauracion-ia-178/README.md).

```mermaid
flowchart TD
  A[Menu flutuante] -->|Configuração de câmera| B[Abrir diálogo]
  B --> R[Ler localStorage vie_restauracion_ia e vie_estabilizacion_imagen]
  R --> C{API de câmera disponível?}
  C -->|Não| D[Pedir HTTPS ou localhost]
  C -->|Sim| E[enumerateDevices]
  E --> F{Há deviceId e rótulos?}
  F -->|Sem permissão ou sem rótulos| G[Mostrar Automática e Permitir câmera]
  G -->|Permitir câmera| H[getUserMedia temporário e parar faixas]
  H --> E
  F -->|Lista disponível| I[Selecionar câmera salva ou Automática]
  I -->|Salvar| J[localStorage vie_camara_id, vie_restauracion_ia e vie_estabilizacion_imagen]
  J --> K[Fechar diálogo]
```

## Funcionamento dos visores

Os três visores usam `iniciarEscanerAmbos()` de `porteria.js`, que abre a câmera e
opera o mesmo leitor `EscaneoBarras`:

- **Câmera direta com QR nativo**: se `BarcodeDetector` expõe `qr_code`, a câmera é
  aberta com `getUserMedia` direto (1920×1080 ideal, câmera salva com fallback
  automático), aplicam-se os controles contínuos de foco, exposição e balanço de
  brancos, e o leitor processa a imagem do `<video>` para QR e códigos de barras. É o
  mesmo caminho para `#reader`, `#reader-guia` e `#reader-pkg`.
- **Fallback de QR sem `BarcodeDetector`**: em `#reader` e `#reader-pkg`, `html5-qrcode`
  é dono da câmera para o QR, e o mesmo laço de `EscaneoBarras` processa códigos de
  barras e atualiza o semáforo sobre o `<video>`. `#reader-guia` mantém a câmera
  direta sem carregar `html5-qrcode` e lê QR só quando o navegador tem
  `BarcodeDetector`. O `porteria.js` carrega `html5-qrcode` de
  `/static/js/vendor/html5-qrcode.min.js` (autoalojada, versão fixada) ao abrir a câmera,
  não ao entrar na página; a CSP só permite scripts da mesma origem.
- Nos três casos, o primeiro leitor que entrega texto o passa ao fluxo existente; se o
  texto for um código curto ou um código de barras com timestamp, é enviado como `code`;
  se for um token assinado, é enviado como `token`. O semáforo vermelho/amarelo/verde e o
  retângulo de leitura são calculados sobre a imagem da moldura e não esperam haver uma
  leitura (ver [escaneo-barras.md](escaneo-barras.md)).

## Inicialização da câmera e fallback

`app/static/js/camara_dispositivo.js`, carregado em `base.html`, expõe
`window.CamaraDispositivo` com a leitura e escrita de `vie_camara_id`,
`restriccionesVideoCamara(opciones, usarAutomatica, idCamara)` e
`esErrorCamaraNoDisponible(err)`. Usam-no `porteria.js`, `identificacion.js` e
`foto_camara.js`. No caminho normal os consumidores delegam em
`window.CamaraDispositivo`; se o módulo não estiver carregado (por exemplo, um HTML
em cache), usam um fallback mínimo local que lê `vie_camara_id`, aplica
`deviceId: {exact: id}` ou `facingMode: {ideal: "environment"}` e reconhece
`OverconstrainedError`/`NotFoundError` por nome e, só quando não há nome, por texto.

`app/static/js/porteria.js` expõe as funções compartilhadas, que delegam em
`CamaraDispositivo` quando disponível e usam esse fallback se faltar:

- `leerCamaraGuardada()` e `guardarCamaraSeleccionada(deviceId)`: leem e escrevem
  `vie_camara_id` com tratamento de erros (por exemplo, modo privado).
- `restauracionIaPermitida()`, `guardarPreferenciaRestauracionIa(activa)`,
  `actualizarEstadoRestauracion()` e `sincronizarConfigRestauracion()`: leem, salvam e
  pintam a preferência `vie_restauracion_ia` por meio de
  `RestauracionBarras.restauracionIaActiva()` e `guardarRestauracionIa()`. A preferência
  só é salva ao pressionar **Salvar**; **Cancelar** descarta a mudança.
- `restriccionesVideoCamara(opciones, usarAutomatica, idCamara)`: devolve
  `{...opciones, deviceId: {exact: String(id)}}` se houver uma câmera salva e a automática
  não for forçada; se não, conserva `opciones.facingMode` quando já vem definido e, se
  faltar, acrescenta `facingMode: {ideal: "environment"}`.
- `iniciarConCamaraSeleccionada(iniciar, opciones)`: envolve `getUserMedia` para a
  câmera direta dos três visores. Pede `width: {ideal: 1920}` e `height: {ideal: 1080}`.
- `iniciarEscanerQrAltaResolucion(...)`: `Html5Qrcode` com `videoConstraints` que combinam
  a câmera escolhida (ou `facingMode: {ideal: "environment"}`) com a resolução ideal
  `1920×1080`. É usado como fallback de QR em `#reader` e `#reader-pkg` quando
  `BarcodeDetector` não suporta `qr_code`.
- `iniciarEscanerAmbos(...)`: ponto de entrada dos três visores. Se houver QR nativo
  (ou o visor não o exigir, como `#reader-guia`), abre a câmera direta, monta o
  `<video>`, aplica `aplicarControlesCamaraDeVideo()` e o zoom, e liga
  `crearBucleLectorBarras()`. Se não houver QR nativo e o visor o exigir, inicia
  `iniciarEscanerQrAltaResolucion()` e liga o mesmo laço sobre esse vídeo. Antes de
  iniciar, espera, se `vie_restauracion_ia` estiver ativa, o carregamento de
  `restauracion_barras.js`.
- `crearBucleLectorBarras(video, opciones)`: temporizador de `150 ms` que cria o leitor
  sobre um `<video>` existente, entrega `alResultado` a cada volta, chama `alValor` e
  `alError`, atualiza o semáforo do visor e expõe `iniciar`, `pausar`, `reanudar` e
  `detener`.
- `crearDetectorCodigo(formatos)`: cria `BarcodeDetector` com os formatos suportados ou
  devolve `null`; os visores passam os formatos de barras e `qr_code`.
- `aplicarControlesCamara(pista)`: se `getCapabilities()` expõe `focusMode`,
  `exposureMode` ou `whiteBalanceMode` com valor `continuous`, os aplica com
  `applyConstraints({advanced: [...]})`; se a pista não os expõe ou os rejeita, a
  câmera continua funcionando igual.
- `fijarIndicadorCamara()`, `ocultarIndicadorCamara()` e
  `actualizarIndicadorCamaraResultado()`: pintam o semáforo vermelho/amarelo/verde e a
  moldura no `.camara-vista` de cada visor com os mesmos textos.

O módulo `restauracion_barras.js` também não é baixado ao entrar em `/guarda` ou
`/guarda/paquetes`. Sua URL versionada viaja em `data-modulo-restauracion` de
`#estado-restauracion`; `configuracion_camara.js` o carrega ao abrir **Configuração de
câmera** e `porteria.js` ao iniciar uma câmera com a preferência ativa. Sem o módulo, `escaneo_barras.js` continua
lendo Code128 com o processamento de imagem normal. O texto inicial de
`#estado-restauracion` é renderizado no template para ser visto sem esperar por JavaScript. O módulo `lector_ctc.js` viaja com os templates da portaria (por `estatico()` depois de `escaneo_barras.js`) porque implementa a ramificação direta CTC; seus pesos `modelo_lector_ctc_b*.json/.bin` e `modelo_lector_ctc_d*.json/.bin` só são solicitados ao ativar `vie_restauracion_ia`.

Se a câmera salva falhar ao iniciar com `OverconstrainedError` ou `NotFoundError`, o
visor tenta uma vez com a câmera automática (`facingMode: {ideal: "environment"}`), mostra o
aviso **A câmera salva não está disponível. Foi usada a câmera automática.** e preserva
a preferência para que o guarda decida se a muda no diálogo. A câmera de documentos
(`identificacion.js`) aplica o mesmo respaldo, conserva `vie_camara_id` e mostra
`js.id.camara_guardada_respaldo` em estado de aviso. O diálogo de foto no desktop repete
esse critério com um aviso `role="status"` e também não apaga a preferência.

## Permissões e estados

Antes de conceder permissão, `enumerateDevices()` pode devolver dispositivos sem rótulo ou
sem `deviceId`. O diálogo não pede a câmera automaticamente: mostra a opção Automática
e o botão **Permitir câmera**. Ao pressioná-lo, chama-se `getUserMedia({video: true})`, as
faixas são paradas imediatamente e a enumeração é refeita.

| Estado | Texto visível |
|---|---|
| Verificando | `Comprobando cámaras…` |
| Permissão pendente | `Permite el uso de la cámara para ver las cámaras disponibles.` |
| Rótulos pendentes | `Se encontraron N cámaras. Permite el uso de la cámara para ver sus nombres.` |
| Sem permissão | `No hay permiso para usar la cámara. Actívalo en los ajustes del navegador y vuelve a intentar.` |
| Sem câmeras | `No se encontró ninguna cámara en este dispositivo.` |
| Sem API ou contexto inseguro | `La cámara requiere conexión segura (HTTPS) o localhost.` |
| Câmera salva desaparecida | `La cámara guardada ya no está disponible. Elige otra o usa la automática.` |
| Erro ao salvar | `No se pudo guardar la preferencia en este navegador.` |
| Erro de enumeração | `No se pudo acceder a la cámara. Intenta de nuevo.` |

O diálogo escuta `devicechange` enquanto está aberto e refaz a enumeração se os
dispositivos mudarem. A lista de opções é construída com `document.createElement` e
`textContent`; nenhum HTML é inserido com nomes de dispositivos.

## Foto pela câmera

Os formulários de foto da encomenda (`/guarda/paquetes`), foto de suporte do documento
(`/guarda`, `/guarda/paquetes` no reclamo de uma encomenda de terceiro com `conFoto: true`
em `renderTercero`, e `/admin/historial`) e foto de suporte (`/soporte`) usam o módulo compartilhado
`app/static/js/foto_camara.js`, carregado em `base.html` antes dos scripts da página. Seu
comportamento depende do ponteiro:

- **Desktop (ponteiro fino)**: o botão para primeiro o escâner de câmera aberto (guia ou
  entrega em encomendas; código do documento na identificação) e abre um `<dialog>` nativo
  com `showModal()`, pré-visualização em `<video>` e som desativado. Pede a câmera salva
  com `deviceId: {exact: id}`; sem preferência ou se o dispositivo falhar com
  `NotFoundError`/`OverconstrainedError`, tenta uma vez com a automática
  (`facingMode: {ideal: "environment"}`), mostra um aviso (`role="status"`, `aria-live="polite"`)
  com o texto de respaldo e conserva `vie_camara_id`. Um `NotAllowedError`,
  `NotReadableError` ou `SecurityError` não tenta de novo e mostra o erro. O diálogo tem título da
  superfície, ajuda visível, estado (`role="status"`), erro (`role="alert"`) e as ações
  **Capturar foto**, **Escolher arquivo** e **Cancelar**, além do ✕. O foco começa em
  **Cancelar** enquanto a permissão é solicitada; com a câmera pronta passa para
  **Capturar foto** se a pessoa não moveu o foco. **Capturar foto** desenha o quadro em um
  `<canvas>` e entrega a cada fluxo um `File` JPEG (`.jpg`, sem EXIF) gerado com
  `toBlob("image/jpeg", 0.9)`; não redimensiona nem comprime: isso continua em
  `comprimirFoto` nas encomendas, `comprimirFotoDocumento` no documento e
  `archivoPreparado` no suporte. Fechar com ✕, **Cancelar**, `Escape` ou clique no fundo para
  todas as trilhas, limpa `video.srcObject` e devolve o foco ao disparador se ainda estiver
  visível.
- **Celular (`pointer: coarse`, `pointer: none` ou sem `matchMedia`)**: não abre diálogo nem
  chama `getUserMedia`; a primeira operação do clique é o `click()` síncrono do
  `<input type="file" capture="environment">` e depois se para o escâner aberto. A câmera
  nativa e a compressão atual não mudam. O seletor nativo do sistema não aceita
  `deviceId`, então a câmera salva não se aplica no diálogo de foto no celular.

Os erros de câmera aparecem em `role="alert"` com textos traduzíveis: permissão negada
(`NotAllowedError`), sem câmera (`NotFoundError`, `OverconstrainedError`), câmera ocupada
(`NotReadableError`, `AbortError`), ou sem API/contexto seguro (`SecurityError` ou ausência de
`mediaDevices`). Uma permissão negada não tenta de novo automaticamente e **Escolher
arquivo** continua disponível em um clique. Uma captura que falha ou é cancelada não apaga uma
foto anterior do formulário. A evidência de QA está em
[`docs/qa/foto-camara-325/README.md`](qa/foto-camara-325/README.md) e a da preferência
compartilhada de câmera em
[`docs/qa/camara-consistencia-328/README.md`](qa/camara-consistencia-328/README.md).

## Acessibilidade e CSP

- O diálogo é um `<dialog>` nativo aberto com `showModal()`, com `aria-labelledby` e
  `aria-describedby`; ao abrir pelo menu flutuante, o menu fecha e o foco volta ao
  gatilho visível ou a `#menu-toggle` se ele ficou oculto; ao abrir pelo botão em linha
  de `/soporte`, o foco volta a esse botão.
- O botão hambúrguer é um `<button>` real com `aria-expanded` e `aria-controls`; o
  painel fecha ao tocar fora ou com `Escape`.
- O seletor de câmera tem rótulo visível; os estados usam
  `role="status"`/`role="alert"` e os botões respeitam os alvos de toque de 44 px.
- Não há scripts nem estilos inline: o comportamento fica em
  `app/static/js/configuracion_camara.js`, `app/static/js/porteria.js`,
  `app/static/js/modo_developer.js` e `app/static/js/app.js`; os estilos em
  `app/static/style.css`.

## Onde fica o código

- `app/templates/base.html`: menu flutuante acessível e bloco `menu_extra`.
- `app/templates/_configuracion_camara.html`: diálogo compartilhado de configuração.
- `app/templates/guarda.html`, `app/templates/guarda_paquetes.html`,
  `app/templates/developer.html` e `app/templates/admin_historial.html`: entrada de menu
  (`menu_extra`), inclusão de `_configuracion_camara.html` e carregamento de scripts;
  `developer.html` e `admin_historial.html` ocultam a restauração experimental.
  `app/templates/soporte.html` inclui `_configuracion_camara.html` com o botão
  secundário em linha ao lado dos controles de foto e mostra só a câmera;
  `admin_historial.html` e `soporte.html` usam a bandeira
  `mostrar_estabilizacion_camara` para decidir se mostram a estabilização.
- `app/templates/_vista_camara.html`: macro compartilhada do visor com o semáforo e a
  ajuda de foco; usada pelos três visores.
- `app/static/js/camara_dispositivo.js`: leitura, escrita e restrições de `vie_camara_id`,
  e reconhecimento de câmera indisponível; carregado em `base.html`.
- `app/static/js/configuracion_camara.js`: controlador compartilhado do diálogo
  (enumeração, persistência e foco), carregado em `base.html`.
- `app/static/js/porteria.js`: helpers de câmera dos visores (semáforo compartilhado e
  inicialização de câmera); `app/static/js/modo_developer.js` mantém a gravação do
  streaming, os metadados e o forçado em memória da restauração.
- `app/static/js/guarda_ingresos.js` e `app/static/js/guarda_paquetes.js`: uso dos
  helpers nos três visores.
- `app/static/js/escaneo_barras.js`: leitor Code128 próprio, recorte do zoom e validação
  de texto livre.
- `app/static/js/foto_camara.js`: diálogo de foto com pré-visualização no desktop e clique
  síncrono no input `capture` no celular; usado por encomendas, documento e suporte.
- `app/static/app.js`: abertura/fechamento acessível do menu flutuante.
- `app/static/style.css`: estilos do menu, do diálogo e do retângulo de guia.

A verificação do seletor de câmera está em
[`docs/qa/selector-camara-164/README.md`](qa/selector-camara-164/README.md). A do leitor
de guias com webcam está em
[`docs/qa/escaneo-webcam-167/README.md`](qa/escaneo-webcam-167/README.md).
