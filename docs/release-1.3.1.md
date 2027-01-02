# SISBOM CLI 1.3.1 — Efetivo, Boletim Interno e Repositório

Atualização da série 1.3. O Mapa de Força, lançado na 1.3.0, continua disponível. Esta versão acrescenta:

| Objetivo | Comando | Limite |
|---|---|---|
| Montar lista para secretaria e cursos | `sisbom dominios planilha LOTACAO --dest efetivo.xlsx` | Identificação, contato e cursos por padrão. Domínios adicionais com `--dominio`. |
| Levantar lacunas cadastrais | `sisbom ficha campos`, `ficha planilha`, `ficha conferir` | Arquivos privados; `ficha aplicar` não grava nesta versão. |
| Consultar Boletim Interno | `sisbom bi contrato`, `bi listar`, `bi lotacoes` | Visibilidade conforme o usuário; retorno vazio ou nulo não prova inexistência. |
| Preparar Boletim Interno | `sisbom bi publicar --help` | Validação local de PDF e metadados. Upload bloqueado nesta versão. |
| Organizar Repositório Institucional | `sisbom repositorio --help` | Classificação em nove categorias, validação local, envio como pendente e acompanhamento. A decisão do gestor não é automatizada. |

## Uso por agentes

1. Comece pelo [guia de agentes](guia-agentes.md) e pelo `--help` do subcomando. Para XLSX, instale o extra `planilhas`.
2. Resolva a lotação e o conjunto de militares antes da exportação. Use só as colunas necessárias. Guarde o XLSX e manifestos em diretório privado; não anexe dados de terceiros a chats ou issues.
3. Distinga consulta, prévia e escrita. Para operações habilitadas, mostre a prévia e peça confirmação vinculada a ela. Se houver erro ou resposta incerta, releia o estado antes de reexecutar.
4. Não substitua operações bloqueadas por chamadas GraphQL/HTTP diretas. Para BI e ficha pessoal, os limites acima valem também para integrações.

Documentação: [Efetivo e BI](efetivo.md) · [Repositório](repositorio.md) · [Mapa de Força](mapa.md).
