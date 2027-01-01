# Mapa de Força — sisbom mapa

Use JSON UTF-8 privado fora do repositório (permissão 600). Não publique arquivo nem saída. Sem `--confirm` a operação apenas consulta e prepara. Confira conta, unidade, intervalos, composição completa e alterações antes de repetir o comando com `--confirm HASH` e autorização explícita. O hash vincula a prévia ao estado lido; não é uma transação nem substitui autorização. Após erro ou timeout, consulte novamente antes de qualquer tentativa.

```sh
sisbom mapa consultar dia.json
sisbom mapa guarnicao gu.json
sisbom mapa guarnicao gu.json --id ID_EXISTENTE
```

Consulta: `date` e `_lotacao`. Pode incluir a véspera. Exemplo fictício de cadastro (substituir todos os dados):

```json
{"date":"2030-01-01","_lotacao":"UNIDADE","atividade":"EXTRA","atividade_extra":"EXERCÍCIO","prefixo":"TESTE 01","odometro":"123","date_start":"2030-01-01","time_start":"07:00","date_end":"2030-01-01","time_end":"19:00","bf_cmt":"CONTATO","str_alteracoes":null,"str_alteracoes_vtr":null,"equipe":[{"matricula":"0000001","str_funcao":"CMT_GU","bo_diaria":false},{"matricula":"0000002","str_funcao":"GUARDA_VIDAS","bo_diaria":true}]}
```

Guarnição com VTR: informe sempre toda a equipe. Omitir integrante na edição o remove. Funções: CMT_GU, SUP_MERGULHO, CMT_COND_VTR, COND_VTR, PILOTO, AUX, GUARDA_VIDAS, OP, MERGULHADOR. Períodos individuais opcionais: dt_inicio_date, dt_inicio_time, dt_fim_date, dt_fim_time. Horário local; máximo 24 horas. O cliente bloqueia sobreposição conservadoramente, inclusive quando apenas parte da equipe coincide.

`autocadastro`: sem equipe ou atividade_extra, com bo_diaria na raiz; `individual`: acrescente matricula. Ambos aceitam --id para edição. Sem VTR, omita prefixo e odometro.

Com --id: `alteracoes` recebe str_alteracoes e/ou str_alteracoes_vtr; `situacao` recebe status (string vazia, inoperante ou baixada); `cad` recebe bo_cad booleano (com --individual somente titular). CAD é separado de DO. O servidor pode normalizar CAD nulo para falso. Com CAD marcado, use a interface oficial para outras edições. Após sucesso confira o ID e os campos relidos. Permissões e validações finais dependem do servidor.
