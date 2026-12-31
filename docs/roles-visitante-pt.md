# Funções do visitante

[Español](roles-visitante.md) | [English](roles-visitante-en.md) | Português | [Français](roles-visitante-fr.md)

## O que resolve

Uma visita é registrada com uma **função do visitante** para que a portaria, os moradores
e a administração saibam com quem estão lidando: um entregador não é o mesmo que um
encanador, um familiar ou um fornecedor. Antes, o formulário só oferecia «Visitante» e
«Entregador»; agora há uma lista de categorias frequentes e a opção **Outro** com um
detalhe editável para os casos que não se encaixam.

A função **não** concede permissões nem muda a validação na portaria: classifica a
visita. Como única exceção operacional no cadastro do morador (`/residente`), escolher
**Entregador ou mensageiro** (`domiciliario`) torna o celular e o e-mail opcionais, marca
os dois campos como **Opcional** e muda as ajudas para baixar a imagem PNG e enviar pelo
chat de apps de entrega (como Rappi), e sugere vigência de `2` horas se ela não foi
alterada manualmente; **Corrigir contato** reflete o papel guardado da visita. Os demais
papéis e as entradas manuais presenciais na portaria mantêm o contato obrigatório.

## Categorias padrão

| Valor salvo | Rótulo visível |
|---|---|
| `visitante` | Visitante |
| `familiar` | Amigo ou familiar |
| `domiciliario` | Entregador ou mensageiro |
| `trabajador` | Trabalhador ou técnico |
| `servicio` | Serviço doméstico |
| `proveedor` | Fornecedor |
| `salud` | Saúde ou cuidador |
| `mascotas` | Passeador de animais |
| `otro` | Outro |

O rótulo do campo é «Função do visitante». Os valores históricos `visitante` e
`domiciliario` continuam válidos.

## Campo editável de «Outro»

Quando o seletor vale `otro`, aparece o campo **Especifique a função** abaixo do
seletor. É obrigatório enquanto está visível, aceita até **60 caracteres** e é salvo em
`visits.visitor_role_otro`; `visits.visitor_role` continua guardando o valor canônico
`otro`.

```mermaid
flowchart TD
  F[Formulário de visita] --> S{Função escolhida}
  S -->|Categoria padrão| R[visitor_role = categoria]
  S -->|Outro| C[Campo Especifique a função visível e obrigatório]
  C -->|Vazio ou só espaços| E[400: Digite a função]
  C -->|Mais de 60 caracteres| L[400: função longa demais]
  C -->|Texto válido| O[visitor_role = outro + visitor_role_otro normalizado]
  R --> A[A visita é salva]
  O --> A
  A --> M[Rótulo legível em tabelas, portaria e Excel]
```

Ao mudar o seletor para uma categoria padrão, o campo é ocultado, limpo e desativado para
não enviar um detalhe antigo. Ao editar uma visita cuja categoria é `otro`, o formulário
mostra o detalhe salvo.

## Onde aparece

A mesma macro do Jinja (`app/templates/_rol_visitante.html`) e o mesmo comportamento de
`app/static/app.js` são usados nos quatro formulários:

- `/residente`: **Nova visita**.
- `/guarda`: **Entrada manual**.
- `/guarda`: **Editar entrada manual** (campo `Outro` sincronizado em
  `app/static/js/guarda_ingresos.js`).
- `/admin/historial`: **Editar entrada manual** (sincronizado em
  `app/static/js/admin_historial.js`).

As tabelas de `/guarda`, `/residente` e `/admin/historial` mostram o rótulo legível da
função; as mensagens da portaria usam `visitor_role_label` e o Excel de entradas exporta
o mesmo rótulo. `GET /api/visits/mine`, `/api/visits` e as respostas de leitura incluem
`visitor_role`, `visitor_role_otro` e `visitor_role_label`.

## Validação e armazenamento

- A lista fechada fica em `VISITOR_ROLES` e os rótulos em `VISITOR_ROLE_LABELS`
  (`app/models.py`). Os templates recebem `VISITOR_ROLE_OPTIONS` e
  `rol_visitante_label` de `app/routers/web.py`.
- Os endpoints de criação do morador, entrada manual e edição da portaria/administração
  usam `_rol_visitante()` em `app/routers/api.py`: valida a categoria, exige o detalhe
  quando é `otro`, colapsa espaços repetidos e limita o texto a 60 caracteres.
- A coluna nova é `visits.visitor_role_otro VARCHAR(60)`, nullable. Em bancos existentes,
  `_ensure_schema()` em `app/main.py` a cria ao iniciar.
- Ao editar, o detalhe anterior é limpo se a função deixar de ser `otro`; o controle de
  edições registra a mudança com o rótulo legível da função.

## Testes

```powershell
.venv\Scripts\python -m pytest tests/test_roles_visitante.py tests/test_sintaxis_js.py -q
bun check
```

As provas de `tests/test_roles_visitante.py` cobrem as opções nos formulários, a criação
com cada categoria, o detalhe normalizado de «Outro», a validação de vazio/longo/função
inválida, a edição que limpa o detalhe ao mudar de categoria e a coluna de função na
exportação para Excel.

A verificação UX/UI com três workers (portaria, morador e administração) e as capturas
estão em [`docs/qa/roles-visitante-160/`](qa/roles-visitante-160/).
