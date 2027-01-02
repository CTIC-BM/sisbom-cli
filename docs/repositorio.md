# SISBOM — Repositório Institucional | cadastro e acompanhamento

Verificação em 01/01/2027. Formulários oficiais `#/internal/cblab/repositorio/gestor` e `curadoria`, serviço Angular e esquema GraphQL. Fluxo do remetente: escolher tipo → selecionar tema existente ou informar novo → preencher metadados → enviar PDF → aguardar curadoria. Não há duas assinaturas distintas demonstradas pelo modelo observado.

## Campos e propriedade

- Gestor/remetente: `tipo`, `nome` (nome_proposto no manifesto), `tema` e anexo obrigatórios na criação. `tema_outro` é convertido em tema, não é campo GraphQL. O CLI aceita só PDF de até 12 MiB e confere assinatura de arquivo e SHA-256. Não valida conteúdo, autenticidade jurídica nem assinatura digital.
- Automáticos: `_id` do registro; `url` do storage; `responsavel` pelo nome curto de me; `data_envio` pelo servidor. `ordem` e `tema_ordem` são inteiros removidos pelo formulário. Demais metadados são String, exceto `_id` (ID).
- `status_doc`: pendente no envio; `revisao` para devolução, `aprovado` para aprovação e `reprovado` para reprovação. `obs_curador` é a observação da curadoria. Não confundir vigência jurídica com decisão do gestor. Não aceitar esses campos do manifesto.
- Diretoria (D): `diretoria_id`, `diretoria_nome`; setor (S): `setor_id`, `setor_nome`. Quando informados, ID e rótulo devem coincidir com `Lotacoes`. Diretoria sem pai e não externa; setor ligado por `_pai == ref` da diretoria. `campos --online` fornece pares válidos. Não inferir setor pela conta.

|Tipo|Campos adicionais da tela|
|---|---|
|legislacao|D; `data_legislacao` YYYY-MM-DD; `tipo_legislacao` Portaria, Regulamento, Decreto, Lei, Instrução Normativa ou Norma; `status_legislacao` Vigente ou Revogada|
|manual|D, S; `data_manual` YYYY-MM; inclui regulamentos, guias e doutrinas|
|planos|D, S; políticas, programas, projetos e planos|
|pop_popi|D; `data_pop` YYYY-MM; `status_pop` Vigente ou Revogado|
|mapeamento|D, S; `tipo_processo` Finalístico, Apoio ou Gerencial|
|gestao_riscos|D, S|
|competencias|D, S|
|producao_academica|`tipo_trabalho` Monografia, Artigo, Dissertação de Mestrado ou Tese de Doutorado; `data_trabalho` ano de 1990 a 2099|
|revogadas|`tipo_original` outra categoria; `data_revogacao` YYYY-MM|

São campos condicionais, não necessariamente obrigatórios no backend. Não preencher datas desconhecidas pela data do upload. O acervo legado pode conter atributos fora do formulário atual.

## Uso

```sh
sisbom repositorio campos --online --tipo pop_popi
sisbom repositorio preparar privado/doc.pdf --tipo pop_popi --nome 'Exemplo' --tema 'Salvamento' --campo data_pop=2026-04 --campo status_pop=Vigente --dest privado/lote.json
sisbom repositorio validar privado/lote.json --raiz privado
sisbom repositorio listar --dest privado/catalogo.json
sisbom repositorio fila --dest privado/fila.json
# Somente após autorização explícita do lote e conferência dos duplicados:
sisbom repositorio cadastrar privado/lote.json --raiz privado --catalogo privado/catalogo.json --diario privado/diario.json --enviar
sisbom repositorio acompanhar --meus --status revisao
sisbom repositorio acompanhar --id ID
sisbom repositorio reconciliar privado/diario.json
```

Guarde arquivos e saídas em diretório privado. `--meus` é filtro por nome curto, sujeito a homônimos. A consulta detalhada por ID mostra os campos completos. Verifique permissões e sigilo antes de anexar: o catálogo sem autenticação retornou inclusive situações não aprovadas. `listar` gera snapshot sem hashes remotos; para comparar conteúdo prévio use catálogo enriquecido com SHA-256. Sem hashes, outro título pode mascarar o mesmo PDF. Revisar antes do envio. Diário por lote: se houver falha após upload, não repetir; reconciliar o ID e conferir o status atual. A reconciliação técnica exige pendente; após decisão, use acompanhar.

## Contrato

`/api-sisbom/graphql`: Repositorio, RepositorioById, CreateRepositorio, UpdateRepositorio, deleteRepositorio, AtualizaStatusRepositorio. O cliente escreve somente CreateRepositorio pendente. Multipart em storage.cbm.rn.gov.br/uploads/index.php, folder repositorio, _id tipo-tema normalizado, arquivo PDF. Fila: /api-sisbom/server_side/repositorio. Homologação, exclusão e edição remota não são executadas. As nove categorias foram exercitadas com transporte HTTP simulado, sem gravar em produção.
