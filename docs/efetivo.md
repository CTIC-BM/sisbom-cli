# Efetivo, domínios funcionais e Boletim Interno

Mapeamento do SISBOM em 02/01/2027 por introspecção do schema e leitura dos
serviços Angular do gestor. Complementa [mapa.md](mapa.md) e
[repositorio.md](repositorio.md).

## Dados pessoais (módulo `ficha`)

`Militar` tem 53 campos; `Pessoa` 31; `Endereco` 8; `ContatoEmergencia` 3;
documentos em `RGInfo`, `TituloInfo`, `CNHInfo`, `CTPSInfo`, `AlistamentoInfo`
e `BancariosInfo`. A tela oficial CRH (`/internal/crh/ficha`) lê
`getPersonalInfo` e grava com `UpdateUser(UserInput)`: o input tem 84 campos
achatados (endereço como `str_cep`, `str_endereco`, `str_numero`...). A tela
envia o registro pessoal inteiro e converte `bo_authorization` em "s"/"n".
Validações observadas: nome, nascimento, sexo, tipo sanguíneo, filiação de pai
e mãe, etnia, naturalidade (UF e cidade), opção religiosa, estado civil, CEP,
logradouro, número, bairro, cidade, UF, celular, e-mail, autorização de
coleta e ao menos um contato de emergência com nome, parentesco e telefone de
DDD. Contato de emergência exige 10 ou 11 dígitos.

Consolidação: `ficha conferir` gera prévia; gravação permanece bloqueada. O comportamento de atualização e o identificador precisam de validação oficial. Os retornos nulos em tentativas com ID incompleto não demonstram falha da busca por ID.

## Domínios funcionais (módulo `dominios`)

Por padrão, identificação, contatos e cursos, com dados funcionais adicionais selecionáveis por `--dominio`. Uma linha por militar, com contagem e resumo por domínio, e uma aba com os
registros brutos de cada consulta.

|Domínio|Consulta|Tipo|Vínculo|
|---|---|---|---|
|Cursos|`MilitarCursos`|`MilitarCurso`|`militar_id`|
|Férias|`FeriasLotacao`|`FeriasMilitar`|`_militar`|
|Licenças|`MilitarLicencas`|`MilitarLicenca`|`_militar`|
|Medalhas|`MilitarMedalhas`|`MilitarMedalha`|`militar_id`|
|Elogios|`Elogios`|`Elogio`|`_militares` (lista)|
|Comportamento|`MilitarComportamentos`|`MilitarComportamento`|`militar_id`|
|Situações e afastamentos|`MilitarSituacaos`|`MilitarSituacao`|`_militar`|
|MATBEL / PPE|`MatbelMilitares`|`MatbelMilitar`|`_militar`|
|Beneficiários e dependentes|`MilitarBeneficiarioRegistros`|`MilitarBeneficiarioRegistro`|`_militar`|
|Doações de sangue|`MilitarDoacoesSangues`|`MilitarDoacoesSangue`|`militar_id`|
|Diárias|`MilitarDiarias`|`MilitarDiaria`|`_escalado`/`_executor`|
|Promoções|`MilitarPromocoes`|`MilitarPromocao`|`_militar`|

Acrescente e remova domínios em `DOMINIOS` (chave, título, consulta, args,
vínculos, campos). Campos candidatos que não existirem no tipo são
descartados; caminhos aninhados (`periods.dt_inicio`) são resolvidos por
introspecção. Consultas que exigem filtro usam literais na query para não
divergir do tipo do argumento. O SISBOM devolve HTTP 429 em rajada: as
chamadas são espaçadas (`PAUSA`).

Outras fontes disponíveis, fora deste módulo: `MilitarFuncao`, `Uniforme`
(21 campos de tamanho), `ArquivosMilitar` (RG, CPF, PIS/PASEP, título, CNH,
doc de origem), `MilitarProvaVida` (29 campos, com declaração de
beneficiários e matriz de conformidade), `SaudePessoa`, `TafTurma`,
`PcaProcesso`, `Inscricao` (34 campos, inclusive dados de endereço e contato),
`MilitarSituacao`, `MilitarRemanejamento`, `MilitarPermuta`,
`MilitarBeneficiario`, `MilitarDependentes`, `TncMilitar` (corte de férias).
A secretaria (SISDO) mantém versão simplificada; o SISBOM é a fonte
completa e por militar.

## Boletim Interno (módulo `bi`)

Telas: `#/internal/admin/boletim-interno` (quais lotações publicam e quem
publica) e `#/internal/cblab/boletim-interno/gestor` (calendário e
publicação).

| Elemento | Detalhe |
|---|---|
|Consulta|`BoletinsInternos(lotacao: String!, ano: Int!, gestor: Boolean)`|
|Campos|`_id`, `_lotacao`, `num`, `date_ref`, `filename`, `created_at`, `lotacao_sigla`, `lotacao_nome`, `autor`|
|Permissões|`BoletimInternoLotacoes` -> `ref`, `str_sigla`, `bo_boletim_interno`, `perfil`, `responsaveis`|
|Upload|`POST {API}/uploads/boletim-interno`, multipart `lotacao`, `num`, `date_ref`, `arquivo` (PDF)|
|Edição|`UpdateBoletimInterno(_id, num, date_ref)`|
|Exclusão|`DeleteBoletimInterno(_id)`|
|Download|`GET {API}/boletim-interno/{id}/arquivo`|

Fluxo da tela: lotação habilitada -> data de referência -> numeração (até 60
caracteres) -> PDF anexado -> `enviar` grava upload e cadastro; `editar`
altera num e data de referência; `remover` exclui. Exclusão é definitiva:
o módulo não a executa. `bi publicar` valida PDF, tamanho, numeração e data,
mostra prévia com hash, mas não envia. A sessão retornou `null` na consulta de permissões e lista vazia nas consultas de BI; isso não comprova inexistência de boletins nem ausência de perfil. O canal de upload ainda requer validação oficial com a CTIC.

## Comandos

```sh
sisbom ficha campos
sisbom ficha planilha "3ª Cia.BM - APODI_CB-2" --dest privado/ficha.xlsx
sisbom dominios catalogo --online
sisbom dominios planilha "3ª Cia.BM - APODI_CB-2" --dest privado/efetivo.xlsx
sisbom bi contrato
sisbom bi lotacoes
sisbom bi listar --lotacao "3ª Cia.BM - APODI_CB-2" --ano 2026 --gestor
```

Planilhas exigem `openpyxl` (`pip install 'sisbom-cli[planilhas]'`) e saem
com permissão 600 em diretório privado: contêm dados pessoais.